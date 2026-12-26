"""Held-out PIO cases. These tests never open a serial port."""
import pathlib
import sys

import pytest

SILICON = pathlib.Path(__file__).resolve().parents[2] / "verif" / "silicon"
sys.path.insert(0, str(SILICON))
import random_second as second


def test_both_axes_observable():
    second.coverage()
    rows = [second.expected(v) for v in second.VARIANTS]
    assert all(r[-1] == rows[0][-1] for r in rows)
    assert second.first.samples(rows[0][-1]) == [0]*4 + [3]*124
    assert sum(len({tuple(r[k]) for r in rows}) == 4 for k in second.IDS) > 0


@pytest.mark.parametrize("variant", second.VARIANTS)
def test_frozen_predictions_and_second_window(variant):
    ids = range(-1, 16)
    want = second.expected(variant)
    raw = second.rehearse(variant, ids)
    assert not second.compare(raw, want, ids)
    lines = raw.splitlines()
    index = next(i for i, line in enumerate(lines) if line.startswith("6 1 "))
    words = lines[index].split()
    words[2 + len(want[6])//2 + 5] = str(int(words[2 + len(want[6])//2 + 5]) ^ 1)
    lines[index] = " ".join(words)
    assert second.compare("\n".join(lines), want, ids) == {6: "repeats differ"}
    with pytest.raises(ValueError, match="control"):
        second.compare(raw.replace("-1 0 8388608", "-1 0 0"), want, ids)


@pytest.mark.parametrize("fault", ("irq", "mov", "divider"))
def test_fitted_rules_are_observable(fault):
    ids = range(-1, 24)
    raw = second.rehearse("late-spend", ids, fault)
    assert second.compare(raw, second.expected("late-spend"), ids)
