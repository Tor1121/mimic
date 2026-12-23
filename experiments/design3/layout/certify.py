# SPDX-License-Identifier: Apache-2.0
"""Join independent route checks on the exact layout, timing and netlist identities."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

from assess import PIN_LIST, LAB, grade, minimum_slacks
from restore import load, digest, require
from reserve.completion import count
from rules import boxes, FIELD
import prechecks

sys.path.insert(0, str(LAB/"checks"))
import pins  # noqa: E402
import inherited  # noqa: E402

REQUIRED = ("logic", "physical", "precheck", "gate")
MODULES = {"gate": ["chip", "features"], "overlay": ["pages"],
           "links": ["overlap", "reports"], "return": ["retry", "recover", "return"],
           "additional": ["additional"]}


def complete(root):
    # Keep the intended checks with *each* archive. A failed suite without
    # a finished marker, even a missing archive, must not disappear.
    plans = [load(p) for p in root.rglob("post-suites.json")]
    require(plans and all(p == plans[0] for p in plans), "Missing or conflicting post-route plans")
    plan = plans[0]
    allowed = set(REQUIRED) | set(MODULES) | {"pair", "inherited"}
    require(isinstance(plan, list) and len(plan) == len(set(plan))
            and set(REQUIRED) <= set(plan) <= allowed, "Invalid post-route plan")
    runs = {}
    reference = None
    for filename in root.rglob("verified.json"):
        if filename.parent.name in allowed:
            require(filename.with_name("finished").is_file(), f"Unfinished check {filename.parent}")
    for path in root.rglob("finished"):
        suite = path.read_text().strip()
        require(suite == path.parent.name and suite in (*REQUIRED, *MODULES, "pair", "inherited") and suite not in runs,
                f"Unknown or duplicate check {path}")
        record = load(path.with_name("verified.json"))
        if reference is None:
            reference = record
        require(record == reference, "Check for a different layout")
        runs[suite] = path.parent
    require(set(runs) == set(plan), f"Post-route suites differ from the plan {set(runs) ^ set(plan)}")
    return reference, runs


def verify_gates(folder, suite, nl):
    chip = LAB.parents[1]
    record = load(folder/"pins/receipt.json")
    require(record["storage"] == "gates" and record["nl_sha256"] == nl, "Wrong gate netlist")
    require(set(record["checks"]) == set(MODULES[suite]), "Wrong pin suite")
    total = 0
    for key, data in record["checks"].items():
        xml = folder/"pins"/(key+".xml")
        # Four of the six feature tests are added by the pinned parent
        # staging patch. All routes use that same unmodified list. The
        # runner has checked the actual staged sources before simulation.
        if key == "features":
            required = load(LAB/"checks/evidence/c2-package.json")["checks"][key]["cases"]
            require(len(set(required)) == 6, "Missing parent tests")
        else:
            required = pins.discovered(chip, key)
        details = pins.receipt(xml, required)
        details["log_sha256"] = digest(xml.with_suffix(".log"))
        require(details == data and data["duration_ns"] > 0, f"Wrong pin receipt {key}")
        total += data["passed"]
        if key == "chip":
            names = [x.get("classname")+"."+x.get("name") for x in ET.parse(xml).findall(".//testcase")]
            require(sha256(("\n".join(names)+"\n").encode()).hexdigest() == PIN_LIST,
                    "Different pin test order")
    if suite == "overlay":
        scan = load(folder/"overlay.json")
        require(scan["circuit"] == nl and scan["sdk"] and scan["mode"] == "both"
                and scan["differences"] == 0 and scan["pixels"], "Overlay mismatch")
    return total


def verify_inherited(folder, variant, nl):
    reference = load(LAB/"checks/tagged.json")
    require(reference["reference"] == inherited.ORIGIN, "Wrong candidate reference")
    reference.update(variant=variant, nl=nl)
    reference["switch"].update(state=inherited.PIN_COUNT[variant], nl=nl)
    reference["address"].update(nl=nl)
    observed = load(folder/"inherited.json")
    require(reference == observed, "Wrong tagged workload or unknown state")
    return observed


def verify_pair(folder, nl):
    traces = folder/"traces"
    rows = [json.loads(line) for line in (folder/"pair.jsonl").read_text().splitlines()]
    require(len(rows) == 2, "Incomplete pair")
    for i, row in enumerate(rows):
        require(row["circuit"] == nl and row["setup_sha256"] == digest(traces/"setup.hex")
                and row["trace_sha256"] == digest(traces/f"{i}.bin"), "Wrong pair trace")
        require(row["clocks"]-row["armed"] == 6448 and row["overlap"] > 0 and
                row["rx_replies"] == ["nak", "nak", "nak" if i else "data", "nak"] and
                row["report"] == "7fc3ff018000a601" and bool(row["corrupt_clocks"]) == bool(i),
                "Wrong pair response")
    return len(rows)


def verify_logic(folder, nl):
    require((folder/"equivalence.sha256").read_text().split()[0] == nl, "Wrong CEC input")
    for fill in ("one", "zero"):
        text = (folder/(fill+".cec")).read_text()
        require("Networks are equivalent" in text and "NOT EQUIVALENT" not in text, f"CEC {fill}")
    bad = (folder/"wrong.cec").read_text()
    require("Verification failed" in bad or "are NOT EQUIVALENT" in bad, "Mutant not rejected")
    return dict(equivalent_zero=True, equivalent_one=True, mutant_rejected=True)


def verify_physical(folder, row):
    rules = load(folder/"rules.json")
    report = folder/"drc.magic.rpt"
    log = folder/"magic-drc.log"
    require(digest(log) == rules["log_sha256"] and digest(report) == rules["report_sha256"], "DRC report changed")
    number = count(log.read_text(), report.read_text(), row[FIELD], rules["boxes"])
    require(number == boxes(report.read_text()).total(), "Inconsistent box counts")
    require(f"{number} inside a macro's outline, 0 outside" in (folder/"boxes.log").read_text(), "Outside marker")
    entries = 0
    if row["variant"] == "two-dev4":
        audit = load(folder/"overlaps.json")
        entries = audit["entries"]
        require(audit == load(folder/"verified.json")["overlaps"]
                and audit["feedback_sha256"] == digest(folder/"feedback.txt")
                and audit["def_sha256"] == row["def_sha256"]
                and entries == row["magic__illegal_overlap__count"], "Different overlap evidence")
        row["overlaps"] = audit
    require((folder/"overlaps.log").read_text().startswith(f"{entries} overlap entries,"), "Overlap")
    latch = (folder/"latches.log").read_text().splitlines()
    require("2963 latches" in latch and "PASS" in latch, "Latch count")
    empty, = re.findall(r": 22 supply stripes on its columns, (\d+) stretches of stripe over empty space",
                        (folder/"supply.log").read_text())
    row["drc_report"] = rules
    row["grid_recheck"] = load(folder.parent/"grid.json")
    return dict(supply_stripes=22, over_empty_space=int(empty), latches=2963,
                magic_inside=number, magic_outside=0, overlap_entries=entries)


def require_inspection(record):
    """Reject preliminary receipts, including a stale base for a delay pass."""
    if "guides" in record["reported_checks"] or "guide_plan" in record:
        require(record["reported_checks"].get("guides") == 0 and
                record.get("guide_plan", {}).get("checked_capture") is True,
                "Missing independent inspection of the captured database")


def certify(root):
    record, runs = complete(root)
    require_inspection(record)
    if "ordinary" in record:
        require_inspection(record["ordinary"])
    row = dict(record["timing"])
    views = record["verified_sha256"]
    nl = views["nl"]
    require(record["requested"] == row["request"] and record["initial"] == row["initial"], "Density mismatch")
    for key in ("variant", "staged_tree", "clock_ns", "librelane_status", "corners",
                "selection", "compare", "ordinary", "guide_plan", "clock_report"):
        if key in record:
            row[key] = record[key]
    row.update(scope="gds", src=record["source"], views=views, gds_sha256=views["gds"],
               routed_netlist_at_ir_sha256=nl, reported_checks=record["reported_checks"])
    require(not any(row["reported_checks"].values()), "Incomplete original collection")
    checks = verify_logic(runs["logic"], nl)
    checks.update(verify_physical(runs["physical"], row))
    pre = runs["precheck"]
    for key in ("nl", "lef", "gds"):
        require(views[key] in [line.split()[0] for line in (pre/"submission.sha256").read_text().splitlines()],
                f"Precheck missing {key}")
    checks["precheck"] = len(prechecks.check(pre/"results.xml"))
    checks["original_pin_list_sha256"] = PIN_LIST
    for suite in MODULES:
        if suite in runs:
            checks["routed_gate" if suite == "gate" else suite] = verify_gates(runs[suite], suite, nl)
    if "pair" in runs:
        checks["pair"] = verify_pair(runs["pair"], nl)
    if "inherited" in runs:
        checks["inherited"] = verify_inherited(runs["inherited"], row["variant"], nl)
    row["checks"] = checks
    row["post_suites"] = sorted(runs)
    row["grade"] = grade(row)
    row["minimum_setup_ns"], row["minimum_hold_ns"] = minimum_slacks(row)
    return row


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("results", type=Path, help="Separate, unpacked result archives for a single route")
    a = p.parse_args()
    print(json.dumps(certify(a.results), indent=2))
