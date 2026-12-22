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

from restore import CURRENT, LEGACY, load, require, toolchain
from reserve.decision import checks_pass as legacy_checks, VIEWS, SLOW, TYP, FAST
import macro_feedback as feedback

LAB = Path(__file__).resolve().parents[1]
IDENTITY = load(LAB/"identity.json")
PIN_LIST = "c92aef52445b1583fced56de94593bc8ae0a3fe40666ae1d6b8d4a0aadc62614"
PLAN = ("physical", "logic", "gate", "inherited", "precheck", "links", "additional",
        "return", "pair", "overlay", "timed-slow", "timed-fast")


def submission(row):
    """A complete exploratory plan can still omit required signoff tests."""
    require(load(LAB/"layout/post-suites.json") == list(PLAN), "Changed signoff requirements")
    require(row.get("post_suites") == sorted(PLAN), "Incomplete layout plan")
    if toolchain(row) == CURRENT:
        require("overlap_review" in row.get("power", {}), "Missing own extraction review")
        reviewed_overlaps(row)
    return row


def reviewed_overlaps(row, *, preview=False):
    """Return the number explicitly justified by this layout's geometry."""
    power = row.get("power", {})
    review = power.get("overlap_review")
    if review is None:
        return 0
    raw = row[feedback.METRIC]
    require(toolchain(row) == CURRENT and power.get("toolchain") == row["toolchain"] and
            power["illegal_overlaps"] == raw and row["reported_checks"].get("overlaps") == 0,
            "Unverified geometry")
    feedback.bind(review, raw, row["def_sha256"], power["feedback_sha256"])
    if not preview:
        require(row["checks"].get("overlap_review") == review and
                row["checks"].get("overlap_entries") == raw, "Different physical overlap check")
    return raw


def checks_pass(row):
    approved = reviewed_overlaps(row)
    if not approved:
        return legacy_checks(row)
    # The earlier scorer expects outstanding violations. Only the two
    # counts passed to that scorer are residuals. Preserve all raw data.
    outstanding = dict(row, checks=dict(row["checks"]))
    outstanding[feedback.METRIC] -= approved
    outstanding["checks"]["overlap_entries"] -= approved
    return legacy_checks(outstanding)


def provenance(row):
    """Refuse a mixed report even if every scalar is independently plausible."""
    version = toolchain(row)
    if version == CURRENT:
        require(row["checks"].get("lef_sha256") == row["toolchain"]["lef_sha256"],
                "Physical checks used a different LEF")
        power = row.get("power", {})
        require(row["reported_checks"].get("power") == 0 and
                power.get("toolchain") == row["toolchain"] and
                power.get("grid") == row["grid_recheck"] and
                power.get("resumed") is ("selection" in row) and
                power.get("illegal_overlaps") == reviewed_overlaps(row) and
                all(power.get(k) == 0 for k in ("lvs_errors", "initial_grid")),
                "Missing or inconsistent dev4 power checks")
    else:
        require("lef_sha256" not in row["checks"] and "power" not in row, "Missing dev4 toolchain")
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
        require(toolchain(origin) == version, "Different original layout toolchain")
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
    """Check numerical margins within one toolchain, including historical diagnostics."""
    require(rows and len({r["src"] for r in rows}) == 1, "Supply routes from just one source")
    versions = {toolchain(row) for row in rows}
    require(len(versions) == 1, "Mixed layout toolchains")
    version, = versions
    grades = [grade(row) for row in rows]
    accepted = [i for i, value in enumerate(grades) if value in ("preferred", "floor")]
    sets = [triple for triple in combinations(accepted, 3)
            if all(len({rows[i][key] for i in triple}) == 3
                   for key in ("initial", "def_sha256", "gds_sha256"))]
    answer = dict(toolchain_version=version, historical=version == LEGACY,
                  grades=grades, qualifying_sets=len(sets), physical_bar=False)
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


def current_decision(rows):
    """The old numerical floor never qualifies a new submission."""
    result = decide(rows)
    require(not result.get("historical"), "Archived rc1 results cannot qualify for submission")
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("record", type=Path, nargs="+")
    p.add_argument("--historical", action="store_true", help="Check archived rc1 numbers only")
    args = p.parse_args()
    rows = [submission(load(f)) for f in args.record]
    result = decide(rows) if args.historical else current_decision(rows)
    require(result["historical"] == args.historical, "Expected historical rc1 profiles")
    print(json.dumps(result, indent=2))
    if not result["physical_bar"]:
        raise SystemExit(1)
