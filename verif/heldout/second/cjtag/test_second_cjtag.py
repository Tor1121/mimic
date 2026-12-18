"""Non-blind second attempt. Compare both complete exchanges, unedited."""
import pytest

from verif.heldout.second.cjtag.driver import source


@pytest.mark.parametrize("index", range(3))
def test_selection(first, index):
    case = first.CASES[index]
    real = first.exchange(case, source())
    diagnostic = first.exchange(case, source(diagnostic=True))
    a = first.check_wire(case, real)
    b = first.check_wire(case, diagnostic, selection=6)
    assert a - b == 5
    assert real[0][a:] == diagnostic[0][b:]
    assert real[1][a:] == diagnostic[1][b:]
    with pytest.raises(AssertionError, match="invalid literal for int.*'0b0NoneNone'"):
        first.judge(real[0])
    assert first.judge(diagnostic[0]) == first.expected(case)


def test_missing_inversion(first):
    case = first.CASES[0]
    wrong = source(diagnostic=True).replace("mov pins, !y", "mov pins, y")
    wire = first.exchange(case, wrong)
    ir, dr, ir_out, dr_out = case
    assert first.judge(wire[0]) == first.expected((ir ^ 15, dr ^ 0xffffffff, ir_out, dr_out))
