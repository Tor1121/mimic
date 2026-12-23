# SPDX-License-Identifier: Apache-2.0
"""Account for every test in the extra all-programs run, including decoder skips."""
from collections import Counter
import json
from pathlib import Path
import re
import sys

from compare_runs import check_input, digest, need, receipt, rows, xfails


def collect(work, directory, confirm=False):
    check_input(work/"e1", "e1")
    check_input(work/"base", "base")
    text = (work/"programs.log").read_text()
    table = work/"programs.tsv"
    ordinary = rows(table)
    need(re.search(r"^2890 passed, 53 skipped, 32 xfailed in ", text, re.M), "Unexpected results")
    need("2922 tests, 7186 chips, 107687358 clocks (43 models that a test made different "
         "from the chip were left out)" in text, "Different exclusions")
    need(len(ordinary) == 2922 and list(map(sum, zip(*ordinary.values()))) == [7186, 107687358],
         "Different replay total")
    expected = re.findall(r"^XFAIL (.*?) - ", text, re.M)
    need(len(set(expected)) == len(expected) == 32 and set(expected) <= ordinary.keys(), "Expected failures")

    device = receipt.collect("device", directory)
    need(json.loads((directory/"receipt.json").read_bytes()) == device, "Device receipt")
    pinned = rows(directory/"device.tsv")
    repeated = rows(directory/"repeat.tsv")
    need(len(repeated) == 4 and "4 passed, 60 deselected" in (directory/"repeat.log").read_text()
         and all(ordinary[k] == v for k,v in repeated.items()), "Four conditional decoders")
    need(len(pinned) == 123 and device["passed"] == 123, "Decoder failures")
    missing = {k: v for k,v in pinned.items() if k not in ordinary}
    skipped = {name: int(n) for n,name in re.findall(
        r"^SKIPPED \[(\d+)\] (tests/\w+\.py):\d+: set MIMIC_DECODERS ", text, re.M)}
    need(Counter(k.split("::")[0] for k in missing) == skipped and len(missing) == 53,
         "Unaccounted decoder skip")
    need(not set(expected) & set(pinned) and all(ordinary.get(k,v) == v for k,v in pinned.items()),
         "Different overlapping cases")
    shared = {k:v for k,v in ordinary.items() if k not in pinned}
    need(len(shared) == 2852 and list(map(sum, zip(*shared.values()))) == [7116, 105554445],
         "Wrong common case set")
    if confirm:
        common = work/"common"
        result = receipt.collect("common", common)
        recorded = rows(common/"common.tsv")
        need(result == json.loads((common/"receipt.json").read_bytes()) and
             list(recorded.items()) == list(shared.items()) and
             expected == xfails(recorded, (common/"pytest.log").read_text()),
             "Different pinned common results")
    return dict(ordinary=dict(table=digest(table), pass_count=2890, skips=skipped, xfailed=32,
                              excluded_models=43, replay_clocks=107687358),
                decoders=dict(table=device["tsv_sha256"], identical_repeats=70, missing_passed=len(missing),
                              extra_clocks=sum(v[1] for v in missing.values()), conditional_repeats=4),
                common_confirmed=confirm, unique=dict(tests=len(ordinary | pinned),
                    passed=len(ordinary | pinned)-len(expected), expected_failures=len(expected),
                    chips=sum(x for x,_ in (ordinary|pinned).values()),
                    clocks=sum(x for _,x in (ordinary|pinned).values())))


if __name__ == "__main__":
    need(sys.argv[3:] in ([], ["--confirm"]), "Use WORK DEVICE [--confirm]")
    print(json.dumps(collect(Path(sys.argv[1]), Path(sys.argv[2]), len(sys.argv)>3), indent=2))
