"""Check the ETR clock plan offline against the published integer calculations."""
from pathlib import Path
import runpy
import sys
from unittest.mock import MagicMock

import pytest


ROOT = Path(__file__).resolve().parents[2]
MHZ = 1_000_000
# System MHz -> feedback multiplier, post-divider 1, post-divider 2.
PLL = {96: (128, 4, 4), 80: (120, 6, 3), 120: (120, 6, 2)}
RATES = (48, 40, 24, 20, 10)


@pytest.mark.parametrize("rate", RATES)
def test_project_clock(rate):
    # The SDK scans down from 133 MHz in 1 MHz steps for an even divisor.
    system = next(s for s in range(133, 47, -1) if s % (2 * rate) == 0)
    feedback, post1, post2 = PLL[system]
    assert 750 <= 12 * feedback <= 1600
    assert 1 <= post2 <= post1 <= 7
    assert 12 * feedback == system * post1 * post2

    # RP2 PWM rounding at prescaler 1. The SDK truncates its 16-bit default.
    hz = rate * MHZ
    ticks = (system * MHZ + hz // 2) // hz
    assert ticks < 65534
    duty = 65535 // 2
    high = (duty * ticks + 32767) // 65535
    assert system * MHZ == ticks * hz
    assert high * 2 == ticks

    guide = (ROOT / "docs/first-day.md").read_text()
    rows = [[cell.strip() for cell in line.strip("|").split("|")]
            for line in guide.splitlines() if line.startswith(f"| {rate} |")]
    assert rows == [[str(rate), str(system), str(ticks), f"{high} / {ticks - high}",
                     "50%", "0 ppm"]]


@pytest.mark.parametrize("rate", (*RATES, None))
def test_connect_uses_sdk_clock_defaults(monkeypatch, rate):
    board = MagicMock()
    monkeypatch.setitem(sys.modules, "machine", MagicMock())
    monkeypatch.setitem(sys.modules, "ttboard.mode", MagicMock())
    monkeypatch.setitem(sys.modules, "ttboard.demoboard", board)
    connect = runpy.run_path(str(ROOT / "sw/board/tt_demo.py"))["connect"]
    if rate is None:
        connect()
        rate = 10
    else:
        connect(clk_hz=rate * MHZ)
    board.DemoBoard.get.return_value.clock_project_PWM.assert_called_once_with(rate * MHZ)
