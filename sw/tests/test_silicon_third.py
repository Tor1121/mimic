"""Small offline regression for the third blind prediction and fault controls."""
import pathlib
import sys

import pytest

SILICON = pathlib.Path(__file__).resolve().parents[2] / "verif" / "silicon"
sys.path.insert(0, str(SILICON))
import random_third as third
import third_check
import third_coverage
import third_faults


def test_writer_coverage():
    counts = third_coverage.counts(third.script(), 3)
    for key in ("joined RX", "joined TX", "OUT PC", "JMP Y--", "IRQ WAIT child", "distinct fractions"):
        assert counts[key] == 256
    assert counts["PIN WAIT child"] + counts["GPIO WAIT child"] == 256
    assert counts["side + delay + EXEC"] == 1024


def test_third_rehearsal_and_stalls():
    want = third.expected()
    ids = range(-1, 24)
    assert third_check.run(3, ids=ids) == {k: want[k] for k in ids}
    assert third.first.samples(want[-1]) == [0]*4 + [3]*124
    for k in range(2048):
        row = want[k]
        assert row[0] >> 20 == 8
        assert row[13] == {0: 12, 1: 13}.get(k % 8, 1)
        if k % 8 == 0:
            assert row[0] & 255 == 128
        elif k % 8 == 1:
            assert row[0] & 255 == 0


def test_third_reader_rejects_corruption():
    rows = third.expected()
    lines = ["# clock 125000000"]
    for k in third.IDS:
        for t in (0, 1):
            lines.append(" ".join(map(str, [k, t, *rows[k]])))
    lines.append("# done")
    assert not third.compare("\n".join(lines))
    lines[4] += " 1"
    assert third.compare("\n".join(lines))
    with pytest.raises(ValueError, match="incomplete"):
        third.compare("\n".join(lines[:-1]))


@pytest.mark.parametrize("fault", third_faults.FAULTS)
def test_third_detects_each_fault(fault):
    want = third.expected()
    got = third_faults.exercise(fault, range(-1, 48))
    assert got[-1] == want[-1]
    assert any(row != want[k] for k, row in got.items())


def test_the_pico_gave_the_third_prediction():
    """All 2,048 pairs and the control, both runs, read on December 26."""
    assert not third.compare((SILICON / "third-2026-12-26.txt").read_text())
