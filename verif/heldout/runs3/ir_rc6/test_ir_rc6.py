"""Run from the repository root with SIGROKDECODE_DIR set to the pinned decoders."""
import random
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
SW = HERE.parents[3] / "sw"
sys.path[:0] = [str(HERE), str(SW), str(SW / "tests")]

import sigrok
from mimic.asm import assemble
from mimic.sim import Sim

from driver import Rc6Rx, Rc6Tx

SOURCE = (HERE / "ir_rc6.pio").read_text()
PROGRAMS = assemble(SOURCE)
SEED = 0x6C6
RATE = 576_000                    # integer dividers 16 and 4 for short simulations
ENV, LED = 0, 12
DECODER = "ir_rc6:ir=0:polarity=active-high"


def presses(kind):
    widths = {"send": (8, 8), "send_a": (14, 8, 8), "send_pace": (16, 15)}[kind]
    rng = random.Random(SEED)
    return [tuple(rng.randrange(1 << n) for n in widths) for _ in range(3)]


def bits(kind, args, toggle):
    """Table order, including the leading one, excluding the start burst."""
    if kind == "send":
        address, command = args
        return f"1000{toggle}{address:08b}{command:08b}"
    if kind == "send_a":
        customer, system, command = args
        return f"1110{toggle}1{customer:014b}{system:08b}{command:08b}"
    prefix, command = args
    return f"11100{prefix:016b}{toggle}{command:015b}"


def capture(kind, rate=RATE, programs=PROGRAMS):
    # Read back the driven bidirectional pad, as on a board.
    sim = Sim(pads=lambda: sim.out[-1] & sim.oe[-1] if sim.out else 0)
    tx = Rc6Tx(sim.host, programs, ENV, LED, clk_hz=rate)
    frames = []
    for toggle, args in zip((1, 0, 1), presses(kind)):
        getattr(tx, kind)(*args)
        frames.append(bits(kind, args, toggle))
    periods = sum(96 + 128 + 32 * (len(frame) + 1) for frame in frames)
    sim.run(round(rate * (periods + 180) / 36_000))
    return sim, frames


def decode(wave, rate):
    fields = sigrok.decode(wave, rate, DECODER, "ir_rc6=fields")
    decoded = sigrok.decode(wave, rate, DECODER, "ir_rc6=bits")
    print(rate, fields)
    return fields, decoded


def check_bits(decoded, frames):
    # The bits row includes a 1 for the start burst.
    assert "".join(decoded) == "".join("1" + frame for frame in frames)


def check_decode(result, frames):
    fields, decoded = result
    check_bits(decoded, frames)
    fields = fields.copy()
    for frame in frames:
        mode = int(frame[1:4], 2)
        header = ["Synchronisation", "Startbit", f"Field: {mode}", f"Toggle: {frame[4]}"]
        assert fields[:4] == header
        del fields[:4]
        if fields[:4] == header:       # some transitions give two identical header annotations
            del fields[:4]
        data = frame[5:]
        # sigrok splits mode 6 at bit 8 or 16, unlike the table's 15-bit prefix.
        split = 16 if mode == 6 and data[0] == "1" else 8
        assert fields[:2] == [f"Address: {int(data[:split], 2):02X}", f"Data: {int(data[split:], 2):02X}"]
        del fields[:2]
    assert not fields


def check_pads(sim, frames, rate):
    """Compare every edge to the table in carrier periods, to one chip clock."""
    envelope = sim.line(ENV)
    start = envelope.index(1)
    assert all(oe & (1 << ENV) for oe in sim.oe[start:])
    periods = []
    for frame in frames:
        periods.extend([1] * 96 + [0] * 32)
        for i, value in enumerate(frame):
            half = 32 if i == 4 else 16
            periods.extend([int(value)] * half + [1 - int(value)] * half)
        periods.extend([0] * 96)

    # Times in quarter periods relative to the first rising edge.
    env_edges = [4 * i for i, level in enumerate(periods) if level != periods[i - 1]]
    led_edges = [4 * i + phase for i, level in enumerate(periods) if level for phase in (1, 2)]
    quarter = round(rate * 256 / 144_000) / 256
    assert len(envelope) - start >= len(periods) * 4 * quarter
    for pad, expected in ((envelope, env_edges), (sim.line(LED), led_edges)):
        actual = [i - start for i in range(1, len(pad)) if pad[i] != pad[i - 1]]
        assert pad[0] == 0 and len(actual) == len(expected)
        for sample, tick in zip(actual, expected):
            assert abs(sample - tick * quarter) <= 1, (sample, tick * quarter)


def test_40_mhz():
    sim, frames = capture("send", 40_000_000)
    check_pads(sim, frames, 40_000_000)
    # At 40 MS/s sigrok omits some Address/Data labels even though it
    # reports every bit. Compare all bits here and both rows in test_table.
    _, decoded = decode(sim.line(ENV), 40_000_000)
    print("40 MS/s bits", "".join(decoded))
    check_bits(decoded, frames)


@pytest.mark.parametrize("kind", ["send", "send_a", "send_pace"])
def test_table(kind):
    sim, frames = capture(kind)
    check_pads(sim, frames, RATE)
    check_decode(decode(sim.line(ENV), RATE), frames)


def test_wrong_program():
    # Consume two bits per Manchester cell. Y's low bit reaches the pad,
    # so this skips alternate bits and eventually sends zeros.
    bad = SOURCE.replace("payload:\n    out y, 1", "payload:\n    out y, 2")
    assert bad != SOURCE
    sim, frames = capture("send", programs=assemble(bad))
    result = decode(sim.line(ENV), RATE)
    with pytest.raises(AssertionError):
        check_decode(result, frames)
    # Require the specific wrong words too. A failed decoder cannot pass.
    corrupted = [frame[:5] + frame[6::2] + "00000000" for frame in frames]
    check_decode(result, corrupted)


def test_repeat():
    sim = Sim(spi=True, pads=lambda: sim.out[-1] & sim.oe[-1] if sim.out else 0)
    tx = Rc6Tx(sim.host, PROGRAMS, ENV, LED, clk_hz=RATE)
    tx.send(0x21, 0x43)
    tx.repeat()
    sim.run(RATE * 13 // 100)
    frame = bits("send", (0x21, 0x43), 1)
    wave = sim.line(ENV)
    check_decode(decode(wave, RATE), [frame, frame])
    first = wave.index(1)
    second = wave.index(1, first + RATE // 20)
    assert second - first == RATE // 10


@pytest.mark.parametrize("kind,length", [("send", 16), ("send_a", 31), ("send_pace", 32)])
def test_receiver(kind, length):
    # A separate source, with the table's literal microseconds and no carrier.
    sim = Sim()
    rx = Rc6Rx(sim.host, PROGRAMS, pin=1, length=length, clk_hz=RATE)

    def drive(level, us):
        sim.pads_in = level << 1
        sim.run(round(RATE * us / 1_000_000))

    for toggle, args in zip((1, 0, 1), presses(kind)):
        drive(0, 2666)
        drive(1, 2666)
        drive(0, 889)
        for i, c in enumerate(bits(kind, args, toggle)):
            us = 889 if i == 4 else 444
            drive(int(c), us)
            drive(1 - int(c), us)
        drive(0, 2666)
        assert rx.poll() == [(toggle, *args)]


@pytest.mark.parametrize("kind,length,widths", [
    ("send", 16, (8, 8)),
    ("send_a", 31, (14, 8, 8)),
    ("send_pace", 32, (16, 15)),
])
def test_loopback_extremes(kind, length, widths):
    """Run all three machines together with minimum and maximum field values."""
    sim = Sim(pads=lambda: sim.out[-1] & sim.oe[-1] if sim.out else 0)
    tx = Rc6Tx(sim.host, PROGRAMS, ENV, LED, clk_hz=RATE)
    rx = Rc6Rx(sim.host, PROGRAMS, pin=ENV, length=length, clk_hz=RATE)
    lo = (0,) * len(widths)
    hi = tuple((1 << width) - 1 for width in widths)
    getattr(tx, kind)(*lo)
    getattr(tx, kind)(*hi)
    sim.run(RATE // 10)
    check_pads(sim, [bits(kind, lo, 1), bits(kind, hi, 0)], RATE)
    assert rx.poll() == [(1, *lo), (0, *hi)]
