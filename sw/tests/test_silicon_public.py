"""Offline integrity checks. No serial device or downloads in CI."""
import csv
from pathlib import Path
import sys

import pytest

PUBLIC = Path(__file__).resolve().parents[2] / "verif/silicon/public"
sys.path.insert(0, str(PUBLIC))
import corpus
import public_pio as host


def test_manifest_and_pin_ownership():
    rows = corpus.declarations()
    assert [int(r["id"]) for r in rows] == list(range(1, 101))
    assert all(len(r["sha256"]) == 64 and len(r["commit"]) == 40 for r in rows)
    assert {int(r["id"]) for r in rows if not r["excluded"]} == set(corpus.PROFILES)
    with (PUBLIC / "settings.csv").open() as f:
        settings = list(csv.DictReader(f))
    assert len(settings) == len(corpus.PROFILES) == 87
    for row in settings:
        groups = [set(map(int, row[key].replace("-", "").split())) for key in ("SM0_GPIO", "SM1_GPIO")]
        assert groups[0].isdisjoint(groups[1])
        assert groups[0] | groups[1] <= set(range(16))


def test_corrupt_cache_rejected(tmp_path):
    row = corpus.declarations()[0]
    (tmp_path / row["sha256"]).write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="SHA-256"):
        corpus.fetch(row, tmp_path)


def test_frozen_format_and_repeat_check():
    predictions = host.expected()
    assert len(predictions) == 270
    lines = ["# public 125000000"]
    for k, fields in predictions.items():
        if "|" not in fields:
            fields = fields + ["|"] + ["0"]*15
        for trial in (0, 1):
            lines.append(f"{k} {trial} " + " ".join(fields))
    lines.append("# done")
    assert not host.compare("\n".join(lines))
    # A wire on a weak pull is not scored at full speed, but its state is.
    first = next(j for j, line in enumerate(lines) if line.startswith("121 0 "))
    for field, wrong in ((2, False), (12, True)):
        changed = lines[first].split()
        changed[field] = str(int(changed[field]) ^ 1)
        assert host.compare("\n".join(lines[:first] + [" ".join(changed)] + lines[first+1:])) == wrong
    altered = lines[2].split()
    altered[2] = str(int(altered[2]) ^ 1)
    lines[2] = " ".join(altered)
    assert host.compare("\n".join(lines))
    with pytest.raises(ValueError):
        host.compare("\n".join(lines[:-1]))


def test_board_cleanup_on_error():
    import types
    from unittest.mock import patch
    mem = {0x50200000: 0}
    for p in (2, 3):
        mem[0x40014004 + 8*p] = 5
        mem[0x4001c004 + 4*p] = 0x56
    old = mem.copy()
    board = types.SimpleNamespace(mem32=mem, freq=lambda: 125000000,
                                  disable_irq=None, enable_irq=None)
    env = {}
    with patch.dict(sys.modules, machine=board), patch("time.sleep_us", None, create=True):
        exec((PUBLIC / "reader.py").read_text(), env)

    def interrupt(*args):
        raise KeyboardInterrupt

    env["capture"] = interrupt
    with pytest.raises(KeyboardInterrupt):
        env["run"]([120] + [0]*8 + [12, 0])
    assert all(mem[k] == v for k, v in old.items())
