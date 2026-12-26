"""Offline checks of the two-writer script, including its raw reading format."""
import importlib.util
import pathlib

import pytest

PATH = pathlib.Path(__file__).resolve().parents[2] / "verif/silicon/random_machines.py"
spec = importlib.util.spec_from_file_location("machines", PATH)
machines = importlib.util.module_from_spec(spec)
spec.loader.exec_module(machines)


def test_all_programs_fit_and_share_the_intended_flag():
    machines.coverage(machines.board())


def test_controls_repeats_and_truncation():
    ids = range(-1, 3)
    raw = machines.rehearse(ids)
    want = machines.predict(raw, ids)
    assert machines.compare(want, raw, ids) == (0, {})
    with pytest.raises(ValueError):
        machines.compare(want, raw.split("# done")[0], ids)

    # Pass the whole stream through one extra pin clock, then corrupt
    # only a single trial. No per-program adjustment should hide it.
    lines = raw.splitlines()
    for j in range(1, len(lines)-1):
        values = list(map(int, lines[j].split()))
        carry = 0
        for n in range(7, 15):
            word = values[n]
            values[n] = carry << 30 | word >> 2
            carry = word & 3
        lines[j] = " ".join(map(str, values))
    assert machines.compare(want, "\n".join(lines), ids) == (1, {})
    lines[3] += " 0"
    assert machines.compare(want, "\n".join(lines), ids) == (1, {0: "repeats differ"})


@pytest.mark.parametrize("fault,k", [("old", 1), ("repeat", 0), ("priority", 12), ("short", 0)])
def test_fault_visible_through_sampler(fault, k):
    ids = (-1, k)
    want = machines.predict(machines.rehearse(ids), ids)
    raw = machines.rehearse(ids, machines.mutant(fault))
    assert machines.compare(want, raw, ids)[1][k].startswith("sample ")
