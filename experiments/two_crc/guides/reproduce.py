# SPDX-License-Identifier: Apache-2.0
"""Inspect the original step-47 input with OpenROAD, optionally testing a fix."""
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import sys

from openroad import Tech, Design

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "design3/layout/guides"))
from runtime import box_coords, guide_data, inventory, fingerprint, file_hash
from stage import ORIGINAL


def load(path):
    spec = importlib.util.spec_from_file_location("planner", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def terminals(block):
    """Net names and every instance and block terminal, including unplaced pins."""
    result = {}
    for net in block.getNets():
        result[net.getName()] = (
            sorted((t.getInst().getName(), t.getMTerm().getName()) for t in net.getITerms()),
            sorted(t.getName() for t in net.getBTerms()))
    return result


def inspect(block, original, fixed):
    report, _, frozen = inventory(block)
    grid = report["geometry"]
    failures = {}
    for name, row in report["records"].items():
        if row["deep"] and row["action"] in ("preserve", "reject"):
            net = frozen[name]
            row["guides"] = [guide_data(g, box_coords(g.getBox())) for g in net.getGuides()]
            row["trigger"] = next(g for g in row["guides"]
                                  if g["box"][0] < grid["right"] and g["box"][1] < grid["top"]
                                  and (row["special"] or g["terminal"] or g["jumper"]))
            failures[name] = row
    if not failures:
        raise ValueError("No protected crossing")
    first = next(iter(failures))
    print("First protected crossing", first, failures[first]["trigger"], flush=True)
    try:
        original.detour(block)
    except ValueError as exc:
        if str(exc) != "a special net or a pin would be disturbed":
            raise
        tb = exc.__traceback__
        while tb.tb_next:
            tb = tb.tb_next
        if tb.tb_frame.f_locals["net"].getName() != first:
            raise ValueError("Original planner selected a different net")
    else:
        raise ValueError("Original failure did not reproduce")
    result = dict(first=first, geometry=grid, protected_crossings=failures, counts=report["counts"])
    if fixed:
        def anchors():
            return sorted((n.getName(), *box_coords(g.getBox()), g.getLayer().getRoutingLevel(),
                           g.getViaLayer().getRoutingLevel(), g.isConnectedToTerm(), g.isJumper(),
                           g.isCongested()) for n in block.getNets() for g in n.getGuides()
                          if g.isConnectedToTerm() or g.isJumper())

        protected = anchors()
        before = terminals(block)
        result["rerouted"] = fixed.detour(block)
        if terminals(block) != before:
            raise ValueError("Net-to-pin connectivity changed")
        if anchors() != protected:
            raise ValueError("A pin or jumper guide changed")
        result["anchors_checked"] = len(protected)
        result["nets_checked"] = len(before)
        result["terminals_checked"] = sum(len(i) + len(b) for i, b in before.values())
        result["connections_sha256"] = sha256(json.dumps(before, sort_keys=True).encode()).hexdigest()
        for name, row in failures.items():
            net = frozen[name]
            row["after_sha256"] = fingerprint(net)
            row["after"] = [guide_data(g, box_coords(g.getBox())) for g in net.getGuides()]
    return result


def main(db, expected, old, out, new=None):
    if file_hash(Path(old)) != ORIGINAL or file_hash(Path(db)) != expected:
        raise ValueError("Original planner or input database mismatch")
    tech = Tech()
    design = Design(tech)
    design.readDb(db)
    report = inspect(tech.getDB().getChip().getBlock(), load(old), load(new) if new else None)
    report.update(original=ORIGINAL, input_odb=expected, fixed=file_hash(Path(new)) if new else None)
    with Path(out).open("x") as f:
        json.dump(report, f, indent=2)
        print(file=f)


if __name__ == "__main__":
    main(*sys.argv[1:])
