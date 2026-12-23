# SPDX-License-Identifier: Apache-2.0
"""Compare two software stacks on the same E2 RTL simulator, test by test."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "design3/checks"))
import receipt
from later import PINS, check_input, digest, need


def rows(path):
    data = path.read_text().splitlines()
    log = {}
    for line in data:
        name, chips, cycles, status = line.split("\t")
        need(status == "identical" and name not in log, name)
        log[name] = int(chips), int(cycles)
    return log


def xfails(data, text):
    progress = text.split("replayed on the Verilog: ", 1)[0]
    marks = "".join(re.findall(r"^([.x]+)(?: +\[ *\d+%\])? *$", progress, re.M))
    need(len(marks) == len(data) and marks.count("x") == 32, "Missing outcome marks")
    return [key for key, status in zip(data, marks) if status == "x"]


def compare(work, mode, reference):
    staged = work / "native-model" / mode
    binary = work / "base/verif/replay/obj_dir/Vreplay_top"
    sim = digest(binary)
    for directory, tree in ((reference, PINS["e1"]), (staged, PINS["base"])):
        need((directory / "tree").read_text().strip() == tree, "Different software input")
        need((directory / "program.sha256").read_text().split()[0] == sim, "Different RTL")
    for key in ("sigrok", "device-files"):
        need((reference / key).read_bytes() == (staged / key).read_bytes(), "Changed " + key)
    expected = receipt.collect(mode, reference)
    need(json.loads((reference / "receipt.json").read_text()) == expected, "Changed reference receipt")
    if mode == "device":
        frozen = HERE.parent / "design3/checks/evidence/e1-device-paired.json"
        need(json.loads(frozen.read_bytes()) == expected, "Different from recorded E1 device suite")
    name = mode + ".tsv"
    ref = rows(reference / name)
    got = rows(staged / name)
    extra = {}
    if mode == "common":
        extra = rows(work / "focused.tsv")
        need(len(extra) == 60 and not ref.keys() & extra.keys(), "Additional coverage")
        need(set(k.split("::")[0] for k in extra) == {"tests/test_crc_seed_paths.py", "tests/test_dual_crc.py"},
             "Unrecognised test")
        log = (staged / "pytest.log").read_text()
        totals = re.findall(r"replayed on the Verilog: (\d+) tests, (\d+) chips, (\d+) clocks", log)
        need(len(totals) == 1 and list(map(int, totals[0])) ==
             [len(got), *(sum(column) for column in zip(*got.values()))], "Incomplete E2 common replay")
        need(re.search(r"^2880 passed, 32 xfailed in ", log, re.M), "Unexpected E2 results")
        excluded = sum(map(int, re.findall(r"(\d+) models that a test made different", log)))
        need(excluded == expected["excluded_models"], "Different exclusions")
        old = xfails(ref, (reference / "pytest.log").read_text())
        need(old == xfails(got, log), "Expected failure list changed")
        expected["xfail_ids"] = old
    else:
        second = receipt.collect(mode, staged)
        need(json.loads((staged / "receipt.json").read_text()) == second, "Changed native receipt")
        need(dict(second, tree=PINS["e1"]) == expected, "Different suite totals or test order")
    need(ref | extra == got, "Different test ID, chip count, clock count or verdict")
    unchanged = "\n".join(line for line in (staged / name).read_text().splitlines()
                          if line.split("\t")[0] in ref) + "\n"
    need(sha256(unchanged.encode()).hexdigest() == expected["tsv_sha256"], "Reference order")
    return dict(**expected, additional_tests=len(extra), native_tsv_sha256=digest(staged / name),
                native_tree=PINS["base"], simulator_sha256=sim)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    p.add_argument("--device", type=Path)
    p.add_argument("--suite", choices=("device", "common", "heldout"))
    args = p.parse_args()
    root = args.work.resolve()
    for key in PINS:
        check_input(root / key, key)
    runs = {"device": args.device or root / "pinned/device", "common": root / "common", "heldout": root / "heldout"}
    results = {k: compare(root, k, v) for k, v in runs.items() if args.suite in (None, k)}
    print(json.dumps(results, indent=2))
