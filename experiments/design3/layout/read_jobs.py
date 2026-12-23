# SPDX-License-Identifier: Apache-2.0
"""Check a raw pilot review or all twelve ZIPs against one pinned dev4 route."""
from argparse import ArgumentParser
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import assess
import certify
import pilot
import ports
import reopen
from restore import HERE, load, require

PILOT = ("physical","precheck")
KEY = re.compile(r"result-((held-)?d3-(e1|c2)-([0-9]{2}))-(.+)")


def select(rows, *, pilot_only):
    """A result filename and its folder must both identify the check."""
    names = reopen.archives.validate(rows)
    expected = set(PILOT if pilot_only else assess.PLAN)
    require(len(names)==len(expected), "Wrong number of result archives")
    route = None
    slots = {}
    for folder, entry in names.items():
        match = KEY.fullmatch(entry["name"])
        require(match and folder==entry["name"], "Unknown result or folder")
        prefix, held, variant, size, suite = match.groups()
        if route is None:
            route = prefix
        require(prefix==route and 35<=int(size)<=65, "Mixed or unrecognised placements")
        require(suite in expected and suite not in slots, "Unexpected result suite "+suite)
        slots[suite] = folder
    require(set(slots)==expected, "Missing suites")
    if pilot_only:
        require(route=="d3-e1-49", "The pilot must be the original E1 layout at 49 percent")
    return route,variant,int(size),bool(held),slots


def read_results(root, slots, external=None):
    """Do not let one ZIP silently supply a marker missing from another."""
    folders = {}
    record = load(external) if external else None
    for suite,name in slots.items():
        folder = root/name
        marks = list(folder.rglob("finished"))
        require(len(marks)==1 and marks[0].parent.name==suite, "Missing or extra check in "+name)
        target = marks[0].parent
        if record is None:
            record = load(target/"verified.json")
        folders[suite] = pilot.review(folder,suite,record)
    return record,folders


def compare_layout(prefix, variant, density, held, record):
    """Require the selected layout and, for a delay pass, its own original."""
    require(("selection" in record)==held and ("ordinary" in record)==held and
            record["power"]["resumed"] is held, "Different kind of layout")
    for key,doc in [(prefix,record)]+([(prefix.removeprefix("held-"),record["ordinary"])] if held else []):
        path = HERE/"evidence"/(key.replace("d3-","")+".json")
        route = load(path)
        require(route["archive"]["name"]==key+"-reports", "Different source archive")
        reopen.bind(route,doc,variant,density)
        require(not any(doc["reported_checks"].values()), "Failed native route check")


def run(rows, cache, scratch, *, fetch=False, pilot_only=False, external=None):
    prefix,variant,density,held,slots = select(rows,pilot_only=pilot_only)
    with TemporaryDirectory(dir=scratch) as folder:
        root = Path(folder)/"unpacked"
        reopen.archives.restore(rows,root,[],cache,fetch)
        record,jobs = read_results(root,slots,external)
        compare_layout(prefix,variant,density,held,record)
        if pilot_only:
            return pilot.pilot(jobs["physical"]/"verified.json",root/slots["physical"],root/slots["precheck"])
        physical = jobs["physical"]
        check = ports.inspect(physical/"checked.def.gz",record["timing"])
        require(check==load(physical/"ports.json"), "Different terminal map")
        pilot.bundle(jobs["precheck"],record["verified_sha256"],assess.LAB.parents[1]/"info.yaml")
        row = assess.submission(certify.certify(root))
        require(row["src"]==record["source"] and row["views"]==record["verified_sha256"],
                "Certificate has different source or views")
        return row


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("manifest", type=Path, help="One placement, in checks/archives.py format")
    p.add_argument("--cache", type=Path, default=Path.cwd())
    p.add_argument("--fetch", action="store_true", help="Use gh to fetch missing ZIPs by ID")
    p.add_argument("--scratch", type=Path, help="Parent of the temporary extraction")
    p.add_argument("--verified", type=Path, help="Also compare to a locally restored verified.json")
    p.add_argument("--pilot-only", action="store_true", help="Two review jobs only, no certificate")
    args = p.parse_args()
    result = run(load(args.manifest),args.cache,args.scratch,fetch=args.fetch,
                 pilot_only=args.pilot_only,external=args.verified)
    print(json.dumps(result,indent=2,allow_nan=False))
