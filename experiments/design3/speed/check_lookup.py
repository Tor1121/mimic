# SPDX-License-Identifier: Apache-2.0
"""Small controls for the private comparison. No simulator or placement required."""
from hashlib import sha256
import json
from pathlib import Path

import pytest

import audit
from prepare import redirect
from compare import inputs, verify

HERE = Path(__file__).resolve().parent


def test_fixtures():
    rows = json.loads((HERE/"fixtures.json").read_text())
    assert {(r["chains"], r["corner"]) for r in rows} == {
        (n, c) for n in (4, 521) for c in ("min", "max")}
    assert sum(r["transitions"] for r in rows) == 2100
    for row in rows:
        n = row["chains"]
        _, sdf, times = inputs(n)
        assert len(times) == row["transitions"] and sdf.count("INTERCONNECT ") == n
        assert row["reference"]["stderr.log"] == sha256(b"").hexdigest()
        assert row["changed_wire"] == "rejected"
        assert audit.counts(" ".join(map(str, row["counts"])), (2*n,)*3)["fallbacks"] == 0
        delta = 6 if row["corner"] == "max" else 0
        plan = {k: t+delta for k, t in times.items()}
        transitions = [(i, v, t) for (i, v), t in plan.items()]
        verify(transitions, plan)
        for broken in (transitions[:-1], transitions + transitions[:1],
                       [(*transitions[0][:2], 0)] + transitions[1:]):
            with pytest.raises(ValueError):
                verify(broken, plan)


def test_prefix(tmp_path):
    left, right = tmp_path/"left", tmp_path/"right"
    same = b"a" * (1024*1024 + 6)
    left.write_bytes(same+b"0")
    right.write_bytes(same+b"1")
    assert audit.matched(left, right, len(same)) == sha256(same).hexdigest()
    for size in (0, -1, len(same)+1, len(same)+2):
        with pytest.raises(ValueError):
            audit.matched(left, right, size)


def test_full_counts():
    counts = [104273, 44120, 203661, 11, 50, 0, 0]
    def text(row):
        return "\t".join(map(str, row)) + "\n"
    total = tuple(counts[:3])
    assert audit.counts(text(counts), total)["checked_ends"] == 50
    for idx in range(len(counts)):
        bad = counts.copy()
        bad[idx] += 1
        with pytest.raises(ValueError):
            audit.counts(text(bad), total)
    for raw in ("", text(counts)*2, text(counts[:-1])):
        with pytest.raises(ValueError):
            audit.counts(raw, total)


def test_redirect_only(tmp_path):
    path = tmp_path/"loader.vpi"
    path.write_bytes(b"file")
    directive = b':vpi_module "/a/b/system.vpi";\n'
    payload = b':vpi_module "audit.vpi";\nother instructions\n'
    assert redirect(directive+payload, path) == f':vpi_module "{path.resolve()}";\n'.encode() + payload
    for raw in (payload, directive*2, b"#"*1100+b"\n"+directive):
        with pytest.raises(ValueError):
            redirect(raw, path)
