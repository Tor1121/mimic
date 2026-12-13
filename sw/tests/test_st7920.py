"""Sitronix ST7920 V4.0. DDRAM p.11, instructions pp.16-17, four-bit
transfers p.25, initialization pp.35-36 and parallel timing pp.41-42.
https://github.com/libdriver/st7920/blob/c642d352c4b5fb3889227fd400ba07f1aab3caaf/datasheet/st7920_datasheet.pdf
"""
import pytest

from mimic.drivers.st7920 import St7920
from mimic.sim import Sim
from util import example

DB4 = 1
BUS = 0x7F << DB4


def writes(sim, ns):
    """Decode on falling E. All times in ns, 2.7 V write limits.
    R/W is tied low and PSB high. Ignore floating pins before setup.
    """
    start = next(i for i, oe in enumerate(sim.oe) if oe & BUS == BUS)
    release = None
    rise = fall = None
    prev_rs = prev_data = enable = 0
    rs_since = data_since = 0
    upper = None
    for i in range(start, len(sim.out)):
        assert sim.oe[i] & BUS == BUS
        t = (i - start) * ns
        pins = sim.out[i] >> DB4
        data, rs, e, reset_n = pins & 15, pins & 16, pins & 32, pins & 64
        if release is None:
            assert not e
            if reset_n:
                assert t >= 10_000                         # Trw
                assert t > 40_000_000                      # power-on wait
                release = t
        assert reset_n or release is None
        if rs != prev_rs:
            assert not enable and (fall is None or t - fall >= 20)   # TAH
            rs_since = t
        if data != prev_data:
            assert fall is None or t - fall >= 20          # TH
            data_since = t
        if e and not enable:
            assert t - rs_since >= 10                      # TAS
            assert rise is None or t - rise >= 1800        # TC
            rise = t
        if enable and not e:
            assert t - rise >= 160                         # TPW
            assert t - data_since >= 40                    # TDSW
            fall = t
            if upper is None:
                upper = (rise, rs, data)
            else:
                begin, register, high = upper
                assert register == rs
                yield begin, fall, bool(rs), (high << 4) | data
                upper = None
        prev_rs, prev_data, enable = rs, data, e
    assert release is not None and not enable and upper is None


def display(sim, ns):
    """Basic instruction set with incrementing DDRAM addresses. A write
    arriving before the busy time expires would be lost.
    """
    init = [0x20, 0x20, 0x0C, 0x01, 0x06]
    ram = bytearray(128)
    pos = 0
    busy_until = 0
    trace = list(writes(sim, ns))
    assert len(trace) >= len(init)
    for i, (begin, end, data, byte) in enumerate(trace):
        assert begin >= busy_until
        clear = not data and byte == 1
        if i < len(init):
            assert not data and byte == init[i]
        if i < 4:                                          # power-on sequence
            busy_until = end + (10_000_000 if clear else 100_000) + 1
        else:                                              # instruction times at 540 kHz
            busy_until = end + (1_600_000 if clear else 72_000)
        if data:
            ram[pos] = byte
            pos += 1
        elif clear:
            ram[:] = b" " * 128
            pos = 0
        elif 0x80 <= byte <= 0xBF:
            pos = 2 * (byte & 63)
        else:
            assert i < len(init)
    return ram


def test_reset_clear_and_addressed_writes():
    sim = Sim()
    lcd = St7920(sim.host, 1, example("st7920"), DB4, clk_hz=1e6)
    lcd.write(2, b"Hello!")
    lcd.write(63, b"AZ")
    sim.run(55_000)
    expected = bytearray(b" " * 128)
    expected[4:10] = b"Hello!"
    expected[-2:] = b"AZ"
    assert display(sim, 1000) == expected

    lcd.clear()
    lcd.write(16, b"\x00\x06\xA1\x40")            # CGRAM and full-width codes
    sim.run(12_000)
    assert display(sim, 1000) == b" " * 32 + b"\x00\x06\xA1\x40" + b" " * 92


def test_reject_partial_words_and_address_overflow():
    sim = Sim()
    lcd = St7920(sim.host, 0, example("st7920"), DB4, clk_hz=40e6)
    for address, data in [(0, b"A"), (63, b"ABCD"), (-1, b"12"), (64, b"12")]:
        with pytest.raises(ValueError):
            lcd.write(address, data)
