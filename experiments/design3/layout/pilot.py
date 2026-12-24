# SPDX-License-Identifier: Apache-2.0
"""Read the pilot's two review archives. Never emit a submission certificate."""
from argparse import ArgumentParser
import json
import math
from pathlib import Path
import re

import assess
import certify
import ports
import prechecks
from restore import CURRENT, digest, load, require, toolchain


def bundle(folder, views, info):
    """The precheck receives a renamed netlist, the GDS, the LEF and the project file."""
    top, = re.findall(r'^\s*top_module:\s*"([^"]+)"', info.read_text(), re.M)
    expected = {"info.yaml": digest(info), top+".v": views["nl"], top+".lef": views["lef"],
                top+".gds": views["gds"]}
    found = {}
    for line in (folder/"submission.sha256").read_text().splitlines():
        value, name = line.split("  ", 1)
        key = Path(name).name
        require(key not in found, "Duplicate precheck input")
        found[key] = value
    require(found == expected, "Different precheck inputs")
    names = prechecks.check(folder/"results.xml")
    require(names == load(folder/"names.json"), "Different precheck list")
    return names


def review(root, name, reference):
    entries = [p for p in root.rglob("finished") if p.parent.name == name]
    require(len(entries)==1 and entries[0].read_text().strip()==name, "Missing or incomplete "+name)
    folder = entries[0].parent
    require(load(folder/"verified.json")==reference, "Different layout for "+name)
    require(load(folder.parent/"post-suites.json")==list(assess.PLAN), "Changed full plan")
    return folder


def pilot(verified, physical, precheck):
    record = load(verified)
    require(toolchain(record)==CURRENT and record["variant"]=="e1" and
            record["requested"]==49 and record["clock_ns"]==20.833333,
            "Expected the frozen 49 percent E1 pilot on dev4")
    e1 = assess.IDENTITY["variants"]["e1"]
    require(record["source"]==e1["src"] and record["staged_tree"]==e1["tree"], "Different circuit")
    certify.require_inspection(record)
    checks = record["reported_checks"]
    require({"measure", "corners", "latches", "supply", "macro_drc", "overlaps",
             "completion", "power"} <= set(checks) and not any(checks.values()) and
            record["librelane_status"]==0, "Incomplete original route")
    flow, power = record["timing"], record["power"]
    require("overlap_review" in power and power["resumed"] is False and
            power["initial_grid"]==power["lvs_errors"]==0, "Missing pilot power evidence")
    for key in ("drc", "antenna", "antenna_pins", "open", "design__lvs_error__count"):
        require(flow[key]==0, "Pilot violation "+key)
    for rail in ("VGND", "VPWR"):
        drop = flow[rail+"_mV"]
        require(flow[rail+"_connected"] and math.isfinite(drop) and drop>=0, "Incomplete IR on "+rail)
    folder = review(physical, "physical", record)
    pre = review(precheck, "precheck", record)
    # An unused input is separate from a critical open. The package
    # inspection checks the location on this exact physical layout.
    unused = []
    if flow["disconnected"] or (folder/"ports.json").exists():
        port_check = ports.inspect(folder/"checked.def.gz", flow)
        require(port_check==load(folder/"ports.json"), "Different package pins")
        unused = port_check["unused"]
    row = dict(flow, toolchain=record["toolchain"], power=power, reported_checks=checks)
    detail = certify.verify_physical(folder, row)
    row["checks"] = detail
    assess.reviewed_overlaps(row)
    views = record["verified_sha256"]
    require(row["grid_recheck"]==power["grid"] and
            all(power["grid"][k]==0 for k in ("grid", "VGND", "VPWR")) and
            all(power["grid"][k+"_sha256"]==views[k] for k in ("odb", "sdc")), "Different grid")
    require(all(row["drc_report"][k+"_sha256"]==views[k] for k in ("def", "gds")), "Different DRC")
    names = bundle(pre, views, assess.LAB.parents[1]/"info.yaml")
    return dict(scope="pilot physical review only", variant="e1", density=record["initial"],
                version=CURRENT, verified_sha256=digest(verified), gds=views["gds"],
                feedback=power["feedback_sha256"], overlaps=detail["overlap_entries"],
                checked_stripes=detail["supply_stripes"], grid=power["grid"], ir=power["ir_sha256"],
                lvs=power["lvs_sha256"], antenna_nets=flow["antenna"], antenna_pins=flow["antenna_pins"],
                unused=unused, rules=detail["magic_inside"], outside=detail["magic_outside"], precheck=names)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("verified", type=Path, help="Restored pilot evidence/verified.json")
    p.add_argument("physical", type=Path, help="Unpacked physical review artifact")
    p.add_argument("precheck", type=Path, help="Unpacked precheck review artifact")
    a = p.parse_args()
    print(json.dumps(pilot(a.verified, a.physical, a.precheck), indent=2, allow_nan=False))
