# SPDX-License-Identifier: Apache-2.0
"""Re-read the original formal and pin suites on staged E2, including the controls."""
from argparse import ArgumentParser
import json
from pathlib import Path
import re
import sys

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
        result = pin_group(work/"base", work/name, storage, pins.CORE)
        need(result["passed"] == 59, "Missing core tests")
        parts[storage] = result
    for name in pins.CORE:
        for field in ("cases", "duration_ns"):
            need(parts["ff"]["suites"][name][field] == parts["latch"]["suites"][name][field],
                 "Different " + field + " for " + name)
    return parts


def packages(work):
    result = {}
    for part, chip in (("package", "pack"), ("links", "base")):
        result[part] = pin_group(work/chip, work/(part+"-rtl"), "ff", dossier.PIN_JOBS[part].split())
    need(result["package"]["passed"] == 73 and result["links"]["passed"] == 10, "Missing packages")
    return result


if __name__ == "__main__":
    checks = dict(cores=cores, packages=packages, formal=formal)
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("group", choices=checks)
    args = parser.parse_args()
    print(json.dumps(checks[args.group](args.work.resolve()), indent=2))
