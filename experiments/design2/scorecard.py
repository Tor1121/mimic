"""Compare a route with the frozen chip at the same requested density."""
import json
import math
import re

from corners import verified
from prepare import HERE, OPTIONS
from combine import SPEC as COMBINED
from guided import SPEC as GUIDED
from routed import SPEC as ROUTED
from repair_trial import TRIALS as REPAIRED

# SHA-256 of the 58 original test names, in run order, one per line.
PIN_LIST = "c92aef52445b1583fced56de94593bc8ae0a3fe40666ae1d6b8d4a0aadc62614"


LAYOUT_OPTIONS = {
    "queuebend": ("queue", "bend"),
    "storeedge": ("store", "edge"),
    "fifthedge": ("fifth", "edge"),
    "rxmargin": ("rxfast", "margin"),
    "queuemargin": ("queue", "margin"),
    "queuepins": ("queue", "pins"),
}


def design(trial):
    if trial == "combined":
        return COMBINED
    if trial == "guided":
        return GUIDED
    if trial == "routed":
        return ROUTED
    if trial in REPAIRED:
        return REPAIRED[trial]
    if trial in LAYOUT_OPTIONS:
        case, timing = LAYOUT_OPTIONS[trial]
        return OPTIONS[case]["timing"][timing]
    return OPTIONS[trial]


def source(trial):
    return design(trial)["source"]


def check_identity(row, trial, density):
    if row["request"] != density:
        raise ValueError("Wrong requested density")
    if trial == "base":
        return
    spec = design(trial)
    if row["src"] != spec["source"]:
        raise ValueError("Wrong hardware")
    # A repair implemented outside src/ can keep the same source ID.
    if (trial in ("combined", "guided", "routed") or trial in LAYOUT_OPTIONS or
            trial in REPAIRED or "staged_tree" in row):
        if row.get("staged_tree") != spec["staged_tree"]:
            raise ValueError("Wrong layout scripts")


def blockers(row):
    """Return physical checks still missing or failing, even for a fast route."""
    issues = []
    if (row.get("scope") != "gds" or row.get("librelane_status") != 0 or
            "diagnostic" in row or "stopped_at" in row):
        issues.append("complete GDS build")
    for key in ("nl_sha256", "def_sha256", "gds_sha256"):
        if not re.fullmatch("[0-9a-f]{64}", row.get(key, "")):
            issues.append(key)
    for key, limit in (("setup_ns", 0.50), ("hold_ns", 0.15)):
        value = row.get(key, math.nan)
        if not math.isfinite(value) or value < limit:
            issues.append(key)
    for key in ("setup_fail", "hold_fail", "slew", "cap", "fanout", "antenna",
                "antenna_pins", "drc", "open", "grid", "design__lvs_error__count",
                "magic__illegal_overlap__count"):
        if row.get(key) != 0:
            issues.append(key)
    if row.get("disconnected") != 1:
        issues.append("unconnected pins")
    for net in ("VPWR", "VGND"):
        drop = row.get(net + "_mV", math.nan)
        if row.get(net + "_connected") is not True or not math.isfinite(drop) or drop < 0:
            issues.append(net)
    checks = row.get("checks", {})
    for key in ("equivalent_zero", "equivalent_one", "mutant_rejected"):
        if checks.get(key) is not True:
            issues.append(key)
    for key in ("supply_stripes", "latches"):
        if checks.get(key, 0) <= 0:
            issues.append(key)
    # The unmodified SRAM in these builds always triggers the known
    # internal markers. An empty DRC report may be an interrupted run.
    if (row.get("magic__drc_error__count", -1) <= 0 or checks.get("magic_outside") != 0 or checks.get("overlap_entries") != 0 or
            checks.get("magic_inside", -1) != row.get("magic__drc_error__count")):
        issues.append("memory geometry")
    if "magic_repeat" in row:
        repeat = row["magic_repeat"]
        if (repeat.get("first_report_bytes") != 0 or repeat.get("first_metric") != 0 or
                repeat.get("repeat_status") != 0 or repeat.get("same_command") is not True or
                repeat.get("same_settings") is not True or repeat.get("count") != checks.get("magic_inside") or
                any(repeat.get(key) != row.get(key) for key in ("def_sha256", "gds_sha256")) or
                not re.fullmatch("[0-9a-f]{64}", repeat.get("report_sha256", ""))):
            issues.append("unverified Magic rerun")
    if checks.get("precheck") != 10:
        issues.append("precheck")
    joint = {source("combined"): COMBINED, source("guided"): GUIDED,
             source("routed"): ROUTED}.get(row.get("src"))
    receiver = row.get("src") in {source("rxfast"), source("rxroute"), source("rxmargin")}
    pin_count = 64 if joint else 61 if receiver else 59
    if joint in (GUIDED, ROUTED) and not verified(row):
        issues.append("timing reports")
    if joint:
        if row.get("staged_tree") != joint["staged_tree"]:
            issues.append("combined source")
        if checks.get("supply_stripes") != 22 or checks.get("latches") != 2963:
            issues.append("combined geometry or latch count")
    if checks.get("routed_gate") != pin_count or checks.get("original_pin_list_sha256") != PIN_LIST:
        issues.append("routed pin tests")
    return issues


def costs(row, base):
    if row["request"] != base["request"]:
        raise ValueError("Different requested densities")
    return {name: row[name] - base[name] for name in ("cells", "area_um2", "macro_um2", "wire_um")}


def margins(rows):
    """Reject any incomplete sweep. The weakest setup and hold can be on different rows."""
    if sorted(row["request"] for row in rows) != [40, 47, 48]:
        raise ValueError("Need all three requested densities")
    if len({(row["src"], row.get("staged_tree")) for row in rows}) != 1:
        raise ValueError("Different source trees")
    if any(blockers(row) for row in rows):
        return None
    return tuple(min(row[key] for row in rows) for key in ("setup_ns", "hold_ns"))


def table(root):
    def load(test, density):
        path = root / f"{test}-{density}.json"
        row = json.loads(path.read_text())
        check_identity(row, test, density)
        return row

    print("Trial         Request   Cells  Cell area  SRAM area     Wire  Setup    Hold  Physical checks")
    trials = {file.stem.rsplit("-", 1)[0] for file in root.glob("*-*.json")}
    for trial in sorted(trials - {"base"}):
        rows = [load(trial, density) for density in (40, 47, 48)]
        for row in rows:
            density = row["request"]
            if "setup_ns" not in row:
                print(trial, density, "stopped at", row["stopped_at"])
                continue
            delta = costs(row, load("base", density))
            failed = blockers(row)
            if "diagnostic" in row:
                result = "repair stopped"
            else:
                result = ", ".join(failed) if failed else "pass"
            print(f"{trial:13} {density:6}% {delta['cells']:+7} {delta['area_um2']:+10,.0f} "
                  f"{delta['macro_um2']:+10,.0f} {delta['wire_um']:+8,} "
                  f"{row['setup_ns']:+7.4f} {row['hold_ns']:+7.4f}  {result}")

        weakest = margins(rows)
        if weakest is not None:
            print(f"  All three physical builds passed. Minimum setup {weakest[0]:+.4f} ns,"
                  f" minimum hold {weakest[1]:+.4f} ns.")
        else:
            print("  No complete passing sweep.")


if __name__ == "__main__":
    table(HERE / "results")
