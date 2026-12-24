# SPDX-License-Identifier: Apache-2.0
"""Bind the scheduler proof record to the variant, arbitrary state, and fault coverage."""
from hashlib import sha256
import json
from pathlib import Path

import schedule


HERE = Path(__file__).resolve().parent


def test_records():
    record = json.loads((HERE/"schedule.json").read_bytes())
    primary = json.loads((HERE/"maps.json").read_bytes())["maps"]
    trials = json.loads((HERE/"prices.json").read_bytes())["experiments"]
    maps = {"e1": primary["e1"], "e2": trials["e2"]}
    assert record["predicted_bits"] == 5 + 5 + 1 + 3 + 1 + 1 + 16 + 1 + 24
    assert record["frames"] == 2
    for path, field in [("schedule.vh", "model"), ("schedule.py", "runner")]:
        assert sha256((HERE/path).read_bytes()).hexdigest() == record[field]
    assert record["witnesses"] == schedule.EXAMPLES
    assert set(schedule.EXAMPLES) == {
        "paused", "slot", "child", "overwrite", "load", "release", "expiry",
        "force_abort", "immediate", "resume", "legacy", "restart",
    }
    faults = {"paused", "retry", "count", "load", "consume", "pick", "replace",
              "restart", "reset", "old", "release", "permission", "timeout"}
    assert set(schedule.CHANGES) | {"timeout"} == faults
    normal = {"sm" + str(i) for i in range(4)}
    for variant in ("e1", "e2"):
        result = record[variant]
        assert result["src"] == schedule.V[variant]["src"]
        assert result["rtl"] == maps[variant]["sm_sha256"]
        cases = result["cases"]
        assert set(cases) == normal | faults
        # The same clean source is elaborated under four different IDs.
        assert len({cases[name] for name in normal}) == 1
        assert len(set(cases.values())) == len(faults) + 1
        assert all(len(bytes.fromhex(v)) == 32 for v in cases.values())
