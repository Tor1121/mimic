# SPDX-License-Identifier: Apache-2.0
"""Recheck recorded trial identity and reject damaged phase coverage."""
from hashlib import sha256
import json

import pytest

from deadlines import HERE, FILES, REFERENCE, check_cases


def table():
    result = {}
    for line in (HERE/"deadlines.tsv").read_text().splitlines():
        key, models, clocks, verdict = line.split("\t")
        assert key not in result and verdict == "identical"
        result[key] = int(models), int(clocks)
    return result


def test_replay():
    rows = table()
    expected = check_cases(rows)
    assert len(rows) == 26
    assert sum(n for n, _ in rows.values()) == 820
    assert sum(n for _, n in rows.values()) == 4392322
    stages = json.loads((HERE.parent/"identity.json").read_bytes())["variants"]
    seen = set()
    binaries = set()
    for record in sorted(HERE.glob("deadlines-*.json")):
        data = json.loads(record.read_bytes())
        variant = data["variant"]
        assert record.name == f"deadlines-{variant}.json" and variant in ("e1", "c2")
        assert data["files"] == FILES and data["upstream"] == REFERENCE
        assert data["source"] == stages[variant]["src"] and data["tree"] == stages[variant]["tree"]
        assert data["summary"] == expected
        assert data["recorder"] == sha256((HERE/"deadlines.tsv").read_bytes()).hexdigest()
        assert data["simulator"] not in binaries and len(bytes.fromhex(data["simulator"])) == 32
        binaries.add(data["simulator"])
        seen.add(variant)
    assert "e1" in seen


@pytest.mark.parametrize("fault", ("drop", "replace", "extra", "phase", "negative", "ghost"))
def test_damage(fault):
    rows = table()
    key = "tests/test_deadlines.py::test_usb_ack[bad-driver]"
    pair = rows[key]
    if fault in ("drop", "replace"):
        del rows[key]
    if fault in ("replace", "extra"):
        rows[key.replace("bad", "something")] = pair
    if fault == "phase":
        rows[key] = (31, pair[1])
    if fault == "negative":
        rows[key] = (pair[0], -1)
    if fault == "ghost":
        rows["tests/test_deadlines.py::test_deadline_numbers"] = (0, 1)
    with pytest.raises(ValueError):
        check_cases(rows)
