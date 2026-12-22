"""Check the published two-feature layout evidence and rank a complete set by hold."""
import argparse
import json
import math
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
SLOW = "nom_slow_1p08V_125C"
FAST = "nom_fast_1p32V_m40C"
TYP = "nom_typ_1p20V_25C"
VIEWS = {"def", "odb", "sdc", "nl", "pnl", "json_h", "vh"}
COST = ("cells", "area_um2", "wire_um", "setup_ns", "hold_ns")


def read(path):
    return json.loads(path.read_bytes())


def baseline(q):
    return read(HERE.parent / "results" / f"routed-{q}.json")


def timing(setup, hold):
    return math.isfinite(setup) and math.isfinite(hold) and setup >= .50 and hold >= .30


def choose(rows):
    """Call after source and physical checks. Missing or repeated requests fail."""
    if sorted(r["request"] for r in rows) != [40, 47, 48]:
        return None
    if not all(timing(r["setup_ns"], r["hold_ns"]) for r in rows):
        return None
    return max(rows, key=lambda r: (r["hold_ns"], r["setup_ns"]))


def checks_pass(r):
    if r["scope"] != "gds" or r["librelane_status"] != 0:
        return False
    errors = ("drc", "open", "antenna", "antenna_pins", "slew", "cap", "fanout", "setup_fail",
              "hold_fail", "grid", "design__lvs_error__count")
    entries = r["magic__illegal_overlap__count"]
    if r.get("variant") == "two-dev4":
        audit = r.get("overlaps", {})
        if (type(entries) is not int or entries < 0 or audit.get("entries") != entries
                or audit.get("def_sha256") != r["def_sha256"]
                or any(not re.fullmatch(r"[0-9a-f]{64}", audit.get(key, ""))
                       for key in ("feedback_sha256", "map_sha256", "extraction_sha256"))):
            return False
    elif entries != 0:
        return False
    if any(r[name] != 0 for name in errors):
        return False
    # Require positive evidence of the known boxes inside this SRAM.
    # A killed process can leave a zero metric and an empty report.
    n = r["magic__drc_error__count"]
    if type(n) is not int or n <= 0:
        return False
    if "selection" in r:
        report = r.get("drc_report", {})
        if report.get("boxes") != n or report.get("def_sha256") != r["def_sha256"]:
            return False
        for key in ("report_sha256", "log_sha256"):
            if not re.fullmatch(r"[0-9a-f]{64}", report.get(key) or ""):
                return False
    c = r["checks"]
    expected = dict(latches=2963, routed_gate=64, precheck=10, supply_stripes=22,
                    equivalent_zero=True, equivalent_one=True, mutant_rejected=True,
                    magic_outside=0, overlap_entries=entries, magic_inside=r["magic__drc_error__count"])
    if any(c.get(k) != v for k, v in expected.items()):
        return False
    if not r["VPWR_connected"] or not r["VGND_connected"] or r["disconnected"] != 1:
        return False
    if not all(0 <= r[rail + "_mV"] < math.inf for rail in ("VPWR", "VGND")):
        return False
    corners = r["corners"]
    if (r["nl_sha256"] != corners["nl_sha256"] or r["setup_ns"] != corners[SLOW]["setup_ns"]
            or r["hold_ns"] != corners[FAST]["hold_ns"]):
        return False
    return all(corners[k][x] == 0 for k in (SLOW, TYP, FAST)
               for x in ("setup", "hold", "cap", "slew", "fanout", "unexplained"))


def verify(r):
    q = r["request"]
    base = baseline(q)
    plan, = [p for p in read(HERE / "paired.json") if p["request"] == q]
    selection = r["selection"]
    ref = read(HERE.parent / "combined/near-pins.json")
    inputs = selection["inputs_sha256"]
    grid = r["grid_recheck"]
    compared = r["compare"]
    added = sum(compared["added"].values())
    branches = r["branches"]
    expected = {k: r[k] - base[k] for k in COST}
    facts = {
        "source": selection["src"] == base["src"] == ref["source"],
        "layout": selection["base"] == ref["staged_tree"],
        "placement": r["initial"] == base["initial"] and r["macro_um2"] == base["macro_um2"],
        "input views": set(inputs) == VIEWS and all(
            inputs[k] == base[k + "_sha256"] for k in ("def", "nl")),
        "requested pins": all(selection[k] == v for k, v in plan.items()
                              if k not in ("report_hashes", "selection_sha256")),
        "pin list": "retry" in selection or selection["selection_sha256"] == plan["selection_sha256"],
        "placement check": compared["positions_checked"] == compared["original_cells_checked"] > 0,
        "pin check": compared["pins_checked"] == selection["selected"],
        "branch count": added == sum(branches.values()) + branches.get("pair", 0),
        "cell count": expected["cells"] == added + r["diodes_after"] - r["diodes_before"],
        "delta": r["change"] == expected,
        "fresh grid": grid["sdc_sha256"] == inputs["sdc"] and
                      grid["grid"] == grid["VPWR"] == grid["VGND"] == 0,
        "gate list": r["checks"].get("original_pin_list_sha256") ==
                     base["checks"]["original_pin_list_sha256"],
        "complete build": checks_pass(base) and checks_pass(r),
    }
    failures = [k for k, ok in facts.items() if not ok]
    if failures:
        raise ValueError(f"{q}% failed " + ", ".join(failures))
    return expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path)
    rows = [read(f) for f in parser.parse_args().files]
    for r in rows:
        print(r["request"], verify(r))
    best = choose(rows)
    if best is None:
        raise SystemExit("No complete set at or above both margins")
    print("Highest fast hold at", best["request"], "percent")
    print("Lowest slow setup", min(r["setup_ns"] for r in rows))
    print("Lowest fast hold", min(r["hold_ns"] for r in rows))


if __name__ == "__main__":
    main()
