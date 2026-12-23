# SPDX-License-Identifier: Apache-2.0
"""Count compared instructions, documented stops and detected watchdog faults."""
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent


def examples(work):
    record = json.loads((HERE/"identity.json").read_text())
    base = work/"base"
    original = base/"src/mimic_sm.v"
    compiled = base/"verif/replay"
    changed = compiled/"mutant/mimic_sm.v"
    fault = b"wdt_cnt <= wdt_cnt + 24'd1"
    assert original.read_bytes().count(fault) == 1
    assert changed.read_bytes() == original.read_bytes().replace(fault, fault[:-1]+b"2")
    raw = (work/"mutant.log").read_text()
    before, after = raw.split("&& ! PYTHONPATH=")
    for log in (before, after):
        assert log.count("replayed on the Verilog: 35 tests, 727 chips, 542272 clocks") == 1
    assert "35 passed in " in before and "34 failed, 1 passed in " in after
    mismatches = re.findall(r"^E +AssertionError: the Verilog differs from the model: clock (\d+):", after, re.M)
    faults = re.findall(r"^FAILED (tests/test_spi_target.py::\S+)", after, re.M)
    assert len(mismatches) == len(faults) == len(set(faults)) == 34
    oracle = (work/"oracle/run.log").read_text()
    assert oracle.splitlines()[:2] == [record["layers"][0][2], record["src"]]
    assert "70 passed in " in oracle and oracle.strip().endswith("completed examples")
    assert "PIO_EXAMPLES 34 24" in oracle and "PIO_THIRD_PARTY 22 11" in oracle
    sections = re.split("^cases: ", oracle, flags=re.M)[1:]
    programs = []
    for text, count in zip(sections, (10000, 3400, 3000), strict=True):
        cases, instructions, errors = map(int, re.match(
            r"(\d+) +instructions compared: (\d+) +mismatching cases: (\d+)", text).groups())
        assert cases == count and instructions > 0 and errors == 0
        reasons = {key: int(n) for n, key in re.findall(r"^ +(\d+) +((?:known:\S+)|starved|deadlock|limit)$", text, re.M)}
        assert sum(reasons.values()) == cases
        corrections, = re.findall(r"^corrections applied to \S+ out32 (\d+), exec16 (\d+)$", text, re.M)
        programs.append(dict(cases=cases, instructions=instructions, mismatches=errors,
                             endings=reasons, corrections=dict(zip(("out32", "exec16"), map(int, corrections)))))
    return dict(source=record["src"], comparisons=programs, assembler=70, example_programs=[34,22],
                watchdog=dict(tests=35, models=727, clocks=542272, original_passed=35, detections=len(mismatches),
                              changed_module_sha256=sha256(changed.read_bytes()).hexdigest(),
                              first_disagreement_by_test=list(map(int,mismatches))),
                simulator_sha256=sha256((compiled/"obj_dir/Vreplay_top").read_bytes()).hexdigest(),
                example_log_sha256=sha256(oracle.encode()).hexdigest(), fault_log_sha256=sha256(raw.encode()).hexdigest())


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Run with assertions enabled")
    print(json.dumps(examples(Path(sys.argv[1])), indent=2))
