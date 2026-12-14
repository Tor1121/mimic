"""Run with SIGROKDECODE_DIR pointing at the round's 71f4514 decoders."""
import random
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
SW = HERE.parents[3] / "sw"
sys.path[:0] = [str(SW), str(SW / "tests"), str(HERE)]

import driver
from mimic.asm import assemble
from mimic.sim import Sim
from sigrok import decode, pack

DECODER = "ac97:sync=0:clk=1:out=2:in=3:rst=4"


def contents():
    """Two different stereo volume registers, then consecutive reads."""
    rng = random.Random(0xAC97)
    for _ in range(3):
        a, b = rng.sample(range(0x10, 0x1a, 2), 2)
        u, v = (rng.getrandbits(16) & 0x9f1f for _ in range(2))
        commands = [(a, u), (b, v), (a, None), (b, None), (None, None), (None, None)]
        playback = [(rng.getrandbits(16), rng.getrandbits(16)) for _ in commands]
        adc = [(rng.getrandbits(16), rng.getrandbits(16)) for _ in commands]
        yield commands, playback, adc


CASES = list(contents())


def exchange(case, divider, programs=driver.PROGRAMS):
    """Both chips see the levels driven by the other before this clock."""
    commands, playback, adc = case
    frames = [driver.playback_frame(*pcm, *cmd) for pcm, cmd in zip(playback, commands)]
    controller, codec = Sim(), Sim()
    driver.controller(controller.host, frames, divider, programs)
    driver.codec(codec.host, adc, divider)
    # Eight startup ticks, two to SYNC, then include the next boundary
    # and its first bit so the analyser sees the end of the last slot.
    clocks = (14 + 512 * len(frames)) * divider
    for _ in range(clocks):
        controller.pads_in, codec.pads_in = codec.out[-1], controller.out[-1]
        controller.run(1)
        codec.run(1)
    assert set(controller.oe[-clocks:]) == {0b10110}
    assert set(codec.oe[-clocks:]) == {0b01001}
    pads = pack(controller.line(driver.SYNC)[-clocks:], codec.line(driver.CLK)[-clocks:],
                controller.line(driver.OUT)[-clocks:], codec.line(driver.IN)[-clocks:],
                controller.line(driver.RESET_N)[-clocks:])
    return pads, controller.host, codec.host


def check_timing(pads, divider, count):
    """Check edges independently of the decoder, including the SYNC lead."""
    starts = []
    for i, level in enumerate(pads):
        assert level & 16                       # active link
        if i < 8 * divider:
            assert level == 16
            continue
        tick = i // divider - 8
        assert (level >> 1 & 1) == (tick % 2 == 0)
        assert (level & 1) == ((tick - 2) % 512 < 32)
        changed = level ^ pads[i - 1]
        if changed & 0b1101:                    # either data line or SYNC
            assert changed & level & 2          # only on BIT_CLK rising
        if changed & level & 1:
            starts.append(i)
    assert len(starts) == count + 1
    for i in starts[:count]:
        assert pads[i] & 12 == 0                # slot 12 LSB
        assert pads[i + 2 * divider] & 12 == 12  # Frame Valid and Codec Ready


def expected(case):
    """Slot values from Tables 9-11. No use of the driver's bit packing."""
    commands, playback, adc = case
    registers = {}
    status = (0x9800, 0, 0)
    sent, returned = [], []
    for (addr, data), (left, right), (al, ar) in zip(commands, playback, adc):
        returned.append(status + (al << 4, ar << 4) + (0,) * 8)
        status = (0x9800, 0, 0)
        if addr is None:
            header = (0x9800, 0, 0)
        elif data is None:
            header = (0xd800, 0x80000 | addr << 12, 0)
            status = (0xf800, addr << 12, registers[addr] << 4)
        else:
            header = (0xf800, addr << 12, data << 4)
            registers[addr] = data
        sent.append(header + (left << 4, right << 4) + (0,) * 8)
    return sent, returned


def slots(pads, rate, direction):
    lines = decode(pads, rate, DECODER, "ac97=slots-" + direction + "-raw", channels=5)
    assert lines and len(lines) % 13 == 0, lines
    return [tuple(int(word, 16) for word in lines[i:i + 13]) for i in range(0, len(lines), 13)]


@pytest.mark.parametrize("case", CASES)
@pytest.mark.parametrize("rate,divider", [(24_576_000, 1), (40_000_000, 2)])
def test_duplex(case, rate, divider):
    pads, controller, codec = exchange(case, divider)
    sent, returned = expected(case)
    check_timing(pads, divider, len(sent))
    assert slots(pads, rate, "out") == sent
    assert slots(pads, rate, "in") == returned
    assert decode(pads, rate, DECODER, "ac97=warnings:errors", channels=5) == []
    assert driver.recorded(controller, len(sent)) == returned
    assert driver.played(codec) == case[1]
    for address, value in case[0][:2]:
        assert codec.store_read(address, 1) == [value]


def test_full_store():
    """End RX at address zero. A full playback FIFO must not stop BIT_CLK."""
    commands = [(0x18, 0), (0x18, None), (None, None), (None, None)] * 8
    playback = [(0x8000, 0x7fff), (0, 0xffff)] * 16
    case = commands, playback, playback[::-1]
    pads, controller, codec = exchange(case, 1)
    sent, returned = expected(case)
    check_timing(pads, 1, 32)
    assert slots(pads, 24_576_000, "out") == sent
    assert slots(pads, 24_576_000, "in") == returned
    assert driver.recorded(controller, 32) == returned
    assert driver.played(codec) == playback[:8]


def test_late_duplex_rejected():
    """One extra bit of delay in the actual PIO program. Keep the judge,
    payload, clock and SYNC unchanged. Require a real, wrong decode."""
    source = (HERE / "ac97.pio").read_text()
    late = assemble(source.replace("wait 1 gpio 0 [2]", "wait 1 gpio 0 [4]"))
    assert late["duplex"].instructions != driver.PROGRAMS["duplex"].instructions
    case = CASES[0]
    pads, _, _ = exchange(case, 1, late)
    got = slots(pads, 24_576_000, "out")
    sent, _ = expected(case)
    assert len(got) == len(sent)
    assert got[0][0] == 0x7c00 != sent[0][0]
    assert got != sent
