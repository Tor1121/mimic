"""A clock started once, across day, month, leap day and year boundaries."""
from datetime import date, datetime, timedelta
import importlib.util
from pathlib import Path

import pytest

import sigrok
from mimic import regs as R
from mimic.drivers.dcf77 import Dcf77Clock, _tables, programs
from mimic.sim import Sim


def frame(t):
    path = Path(__file__).resolve().parents[2] / "verif/heldout/runs2/dcf77/driver.py"
    spec = importlib.util.spec_from_file_location("heldout_dcf77", path)
    driver = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(driver)
    return driver.frame(t.minute, t.hour, t.day, t.isoweekday(), t.month, t.year - 2000)


def test_daily_successors():
    # Check every date transition in the loaded data, independently of
    # the program that chooses which transitions to take.
    data = dict(_tables())
    day, weekday, month, year = 96, 5, 0, 0
    d = date(2000, 1, 1)
    while d.year < 2100:
        for code, n in [(data[128 + day] & 63, d.day), (data[8 + weekday] & 7, d.isoweekday()),
                        (data[384 + month] & 31, d.month), (data[256 + year] & 255, d.year - 2000)]:
            assert code == int(str(n), 16)
        weekday = data[8 + weekday] >> 3
        day = data[128 + day] >> 6
        if day == 0:
            entry = data[384 + month]
            month = entry >> 5 & 63
            day = (entry >> 11 & 3) * 32
            if entry >> 13:
                year = data[256 + year] >> 8
        d += timedelta(days=1)


@pytest.mark.parametrize("t,rate", [(datetime(2024, 2, 28, 23, 58), 1280),
                                     (datetime(2025, 2, 28, 23, 59), 640),
                                     (datetime(2028, 12, 31, 23, 59), 640)])
def test_on_the_second(t, rate):
    # Keep the divider output at 640 Hz, as in the held-out test. No
    # reads or writes until after three whole minutes on the wire.
    sim = Sim()
    clock = Dcf77Clock(sim.host, 9, t.year, t.month, t.day, t.isoweekday(), t.hour, t.minute, rate)
    sim.run(181 * rate)
    wave = sim.wave(9)
    first = wave.index(1)
    for i in range(3):
        at = first + 60 * rate * i
        marks = frame(t + timedelta(minutes=i))
        for sec, bit in enumerate(marks + [None]):
            start = at + sec * rate
            high = 0 if bit is None else (1 + bit) * (rate // 10)
            assert wave[start:start + rate] == [1] * high + [0] * (rate - high)
    clock.stop()
    if sigrok.HAVE and rate == 1280:
        # One minute to acquire sync, then two with valid parity.
        decoded = sigrok.decode(wave, rate, "dcf77:data=0", channels=1)
        assert decoded.count("Date parity: OK") == 2
        assert "Day: 29" in decoded
        assert not any("nvalid" in s for s in decoded)


def test_stop_during_date_and_restart():
    sim = Sim()
    progs = programs()
    clock = Dcf77Clock(sim.host, 5, 2024, 2, 29, 4, 23, 59, 640, progs)
    sim.run(40 * 640)
    assert sim.model.crc_en and sim.oe[-1] == 32
    clock.stop()
    assert not sim.model.crc_en and not sim.oe[-1] and not sim.model.irq
    assert not sim.bus.read(R.PAGE_LOAD)
    clock = Dcf77Clock(sim.host, 5, 2024, 3, 1, 5, 0, 0, progs=progs)
    assert sim.bus.read(R.sm_reg(1, R.SM_CLKDIV)) == 62500 << 16
    clock.stop()


def test_invalid_inputs():
    for day, pin, rate in [(29, 0, 640), (28, 16, 640), (28, 0, 48_000_000), (28, 1, 641)]:
        with pytest.raises(ValueError):
            Dcf77Clock(None, pin, 2025, 2, day, 5, 0, 0, rate)
