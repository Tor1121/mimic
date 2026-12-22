# SPDX-License-Identifier: Apache-2.0
"""Decide the three-density physical requirement without rounding the numbers.

A physical pass is necessary. Functional and independent software evidence
for that same source are separate requirements for the submission decision.
"""
import argparse
from itertools import combinations
import json
import math
from pathlib import Path
import re

from restore import load, require
from reserve.decision import checks_pass, VIEWS, SLOW, TYP, FAST

LAB = Path(__file__).resolve().parents[1]
IDENTITY = load(LAB/"identity.json")
PIN_LIST = "c92aef52445b1583fced56de94593bc8ae0a3fe40666ae1d6b8d4a0aadc62614"
PLAN = ("physical", "logic", "gate", "inherited", "precheck", "links", "additional",
        "return", "pair", "overlay", "timed-slow", "timed-fast")


def submission(row):
    """A complete exploratory plan can still omit required signoff tests."""
    require(load(LAB/"layout/post-suites.json") == list(PLAN), "Changed signoff requirements")
    require(row.get("post_suites") == sorted(PLAN), "Incomplete layout plan")
    return row


def provenance(row):
    """Refuse a mixed report even if every scalar is independently plausible."""
    doc = IDENTITY if row["variant"] == "b1" else IDENTITY["variants"][row["variant"]]
    require(row["src"] == doc["src"] and row["staged_tree"] == doc["tree"], "Wrong source or tree")
    require(row["clock_ns"] == 20.833333, "Expected 48 MHz")
    views = row["views"]
    for k in ("nl", "def", "gds", "lef", "sdc", "odb"):
        require(re.fullmatch("[0-9a-f]{64}", views[k]), f"Bad digest for {k}")
    for k in ("nl", "def", "gds"):
        require(views[k] == row[k+"_sha256"], f"Unmatched {k}")
    require(row["checks"]["original_pin_list_sha256"] == PIN_LIST, "Changed original pin tests")
    require(row["drc_report"]["def_sha256"] == views["def"] and
            row["drc_report"]["gds_sha256"] == views["gds"] and
            row["drc_report"]["boxes"] == row["magic__drc_error__count"], "Changed rule record")
    grid = row["grid_recheck"]
    require(grid["odb_sha256"] == views["odb"] and grid["sdc_sha256"] == views["sdc"]
            and grid["grid"] == grid["VPWR"] == grid["VGND"] == 0, "Grid mismatch")
    require(row["routed_netlist_at_ir_sha256"] == views["nl"], "IR netlist mismatch")
    require(row["corners"]["nl_sha256"] == views["nl"], "Corner mismatch")
    require(all(math.isfinite(row[k]) for k in ("setup_ns", "hold_ns", "initial", "request")),
            "Non-finite route")
    require(0 < row["initial"] <= 100 and 0 < row["request"] <= 100, "Invalid density")
    require(all(math.isfinite(row[k]) and row[k] > 0 for k in
                ("cells", "area_um2", "macro_um2", "wire_um")), "Invalid area or wire length")
    if "selection" in row:
        plan, comp, origin = row["selection"], row["compare"], row["ordinary"]
        require(plan["src"] == origin["source"] == row["src"] and plan["base"] == row["staged_tree"],
                "Wrong ordinary source")
        require(plan["request"] == origin["requested"] == row["request"] and
                origin["initial"] == row["initial"], "Changed placement input")
        require(set(plan["inputs_sha256"]) == VIEWS and all(
            origin["verified_sha256"][k] == plan["inputs_sha256"][k] for k in VIEWS),
            "Different ordinary inputs")
        require(comp["positions_checked"] == comp["original_cells_checked"] > 0 and
                comp["pins_checked"] == plan["selected"] > 0, "Unverified move")
        require(views["sdc"] == plan["inputs_sha256"]["sdc"], "New constraint")
        require(len(plan["report_hashes"]) == 6 and comp["added"], "Missing delay evidence")
    return True


def minimum_slacks(row):
    """Use all six numbers. Keep the inherited slow/fast fields intact."""
    corners = row["corners"]
    result = []
    for key in ("setup_ns", "hold_ns"):
        values = [corners[c].get(key) for c in (SLOW, TYP, FAST)]
        require(all(type(v) in (int, float) and math.isfinite(v) for v in values),
                f"Bad corner value for {key}")
        result.append(min(values))
    return tuple(result)


def grade(row):
    provenance(row)
    setup, hold = minimum_slacks(row)
    if not checks_pass(row):
        return "check failed"
    if min(setup, hold) <= 0:
        return "timing failed"
    if setup < .5 or hold < .15:
        return "positive only"
    return "preferred" if hold >= .30 else "floor"


def decide(rows):
    """Permit more than three samples. Never count two runs of one placement."""
    require(rows and len({r["src"] for r in rows}) == 1, "Supply routes from just one source")
    grades = [grade(row) for row in rows]
    accepted = [i for i, value in enumerate(grades) if value in ("preferred", "floor")]
    sets = [triple for triple in combinations(accepted, 3)
            if all(len({rows[i][key] for i in triple}) == 3
                   for key in ("initial", "def_sha256", "gds_sha256"))]
    answer = dict(grades=grades, qualifying_sets=len(sets), physical_bar=False)
    if not sets:
        return answer

    margins = [minimum_slacks(r) for r in rows]

    def worst(triple):
        return tuple(min(margins[i][index] for i in triple) for index in (1, 0))

    chosen = max(sets, key=worst)
    hold, setup = worst(chosen)
    pick = max(chosen, key=lambda i: margins[i][::-1])
    answer.update(physical_bar=True, preferred=hold >= .30, selection=chosen, recommended=pick,
                  minimum_hold_ns=hold, minimum_setup_ns=setup, src=rows[pick]["src"],
                  selected_netlist=rows[pick]["nl_sha256"])
    return answer


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("record", type=Path, nargs="+")
    args = p.parse_args()
    result = decide([submission(load(f)) for f in args.record])
    print(json.dumps(result, indent=2))
    if not result["physical_bar"]:
        raise SystemExit(1)
