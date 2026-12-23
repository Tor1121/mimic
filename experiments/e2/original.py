# SPDX-License-Identifier: Apache-2.0
"""Re-read the original formal and pin suites on staged E2, including the controls."""
from argparse import ArgumentParser
import json
from pathlib import Path
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

from later import PINS, check_input, digest, need

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "design3/checks"))
import dossier
import pins


def formal(work):
    check_input(work / "formal", "base")
    path = work / "properties"
    expect = json.loads((HERE / "identity.json").read_text())
    source = (path / "src").read_text().strip()
    tree = (path / "tree").read_text().strip()
    need(source == expect["src"] and tree == PINS["base"], "Different formal input")
    log = (path / "run.log").read_text()
    need(log.splitlines()[:2] == [tree, source] and log.splitlines()[-1] == "completed formal",
         "Incomplete proof suite")
    counts = dossier.proofs(log)
    need("NOT CAUGHT" not in log and "NOT PROVEN" not in log, "Unexpected fault control")
    return dict(tree=tree, src=source, counts=counts, log_sha256=digest(path/"run.log"),
                proof_sets=dossier.BASE, program_positive=dossier.PROGRAM_PASS,
                program_negative=dossier.PROGRAM_FAULT)


def pin_group(chip, folder, storage, groups):
    check_input(chip, "base")
    path = folder / "receipt.json"
    recorded = json.loads(path.read_bytes())
    need(recorded["tree"] == PINS["base"] and recorded["storage"] == storage, "Pin inputs")
    need(set(groups) == set(recorded["checks"]), "Pin suite names")
    results = {}
    for name in groups:
        log = folder / (name+".log")
        xml = folder / (name+".xml")
        raw = pins.receipt(xml, pins.discovered(chip, name))
        raw["log_sha256"] = digest(log)
        need(raw["duration_ns"] > 0 and raw == recorded["checks"][name], "Changed " + name)
        if name == "lockstep":
            clocks, = re.findall(r"lockstep clean: 20 seeds, (\d+) cycles compared", log.read_text())
            need(int(clocks) == 109379, "Different lockstep stimulus")
            raw["random_cycles"] = int(clocks)
        results[name] = dict(**raw, xml_sha256=digest(xml))
    return dict(tree=PINS["base"], storage=storage, receipt_sha256=digest(path), suites=results,
                passed=sum(row["passed"] for row in results.values()))


def cores(work):
    parts = {}
    for storage, name in (("ff", "core-all"), ("latch", "core-latch")):
        required = set(dossier.PIN_JOBS[storage].split()) | {"measured"}
        first = pin_group(work/"base", work/name, storage, ("lockstep", "edges", "two"))
        last = pin_group(work/"base", work/(storage+"-extra"), storage, ("measured", "outputs", "order"))
        merged = first["suites"] | last["suites"]
        passed = first["passed"] + last["passed"]
        need(required == set(merged) and passed == 58, "Missing E1 core tests")
        parts[storage] = dict(tree=PINS["base"], storage=storage, suites=merged, passed=passed,
                              receipts=[p["receipt_sha256"] for p in (first, last)])
    for name in parts["ff"]["suites"]:
        for field in ("cases", "duration_ns"):
            need(parts["ff"]["suites"][name][field] == parts["latch"]["suites"][name][field],
                 "Different " + field + " for " + name)
    return parts


def issue(work):
    """Report the separate immediate-issue test, including both negative controls."""
    check_input(work/"e1", "e1")
    check_input(work/"base", "base")
    positive = work/"issue-d2"
    tree = dossier.VARIANTS["d2"]["tree"]
    subprocess.run(["git", "diff", "--exit-code", tree], cwd=positive, check=True)
    result = {}
    for storage in ("ff", "latch"):
        reference = work/("issue-d2-" + storage)
        doc = json.loads((reference/"receipt.json").read_bytes())
        expected = pins.discovered(positive, "issue")
        raw = pins.receipt(reference/"issue.xml", expected)
        raw["log_sha256"] = digest(reference/"issue.log")
        need(doc == dict(tree=tree, storage=storage, checks=dict(issue=raw)), "Wrong positive control")
        need(raw["duration_ns"] == 119161 and raw["passed"] == 1, "Different positive control")
        counts, = re.findall(r"Issue (\d+) clocks, forced (\d+), child (\d+), delayed (\d+), queued (\d+)",
                             (reference / "issue.log").read_text())
        activity = dict(zip(("clocks", "forced", "child", "delayed", "queued"), map(int, counts)))
        need(all(activity.values()) and activity["queued"] == 768, "Missing issue coverage")
        rows = {"d2": dict(tree=tree, verdict="PASS", **raw, **activity)}
        messages = []
        for variant, label in (("e1", "e1"), ("base", "e2")):
            folder = work / f"issue-{label}-{storage}"
            xml, log = folder/"issue.xml", folder/"issue.log"
            text = log.read_text()
            case, = ET.parse(xml).findall(".//testcase")
            failure, = case
            reason = failure.attrib["error_msg"]
            need(case.attrib["classname"] + "." + case.attrib["name"] == expected[0] and
                 float(case.attrib["sim_time_ns"]) == raw["duration_ns"], "Different negative control")
            need(failure.tag == "failure" and failure.attrib["error_type"] == "AssertionError" and
                 reason.startswith("Counter({'queued': 1536,") and
                 'assert all(n["issued", i, op] for i in range(4) for op in range(8)), n' in text and
                 "TESTS=1 PASS=0 FAIL=1 SKIP=0" in text, "Unexpected issue failure")
            need((work/variant/"src/mimic_core.v").as_posix() in text and
                 ("-DLS_LATCH=1" in text) == (storage == "latch"), "Different compiled control")
            messages.append(re.sub(r"at 0x[0-9a-f]+>", "at ADDR>", reason))
            rows[label] = dict(tree=PINS[variant], verdict="FAIL", queued=1536, issued=0,
                               duration_ns=raw["duration_ns"], xml_sha256=digest(xml), log_sha256=digest(log))
        need(messages[0] == messages[1], "Different assertion message")
        result[storage] = rows
    return result


def packages(work):
    result = {}
    for part, chip in (("package", "pack"), ("links", "base")):
        result[part] = pin_group(work/chip, work/(part+"-rtl"), "ff", dossier.PIN_JOBS[part].split())
    need(result["package"]["passed"] == 73 and result["links"]["passed"] == 10, "Missing packages")
    return result


if __name__ == "__main__":
    checks = dict(cores=cores, issue=issue, packages=packages, formal=formal)
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("group", choices=checks)
    args = parser.parse_args()
    print(json.dumps(checks[args.group](args.work.resolve()), indent=2))
