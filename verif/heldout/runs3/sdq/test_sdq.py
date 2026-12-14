"""From this directory run pytest -q -s with the pinned SDQ decoder installed."""

import random
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
SW = HERE.parents[3] / "sw"
sys.path[:0] = [str(HERE), str(SW), str(SW / "tests")]

from mimic.asm import assemble
from mimic.sim import Sim
from sigrok import decode

from driver import Controller, crc8, load_device

SOURCE = (HERE / "sdq.pio").read_text()
HZ = 40_000_000
US = HZ // 1_000_000
SEED = 0x2022A
SERIAL = bytes.fromhex("00 ff 80 01 a5 3c")
STATUS = bytes.fromhex("fe ff fd ff ff ff ff 00")


def bench(image, source=SOURCE, spi=False):
    # Two pads shorted together with a pull-up. No software protocol peer.
    sim = Sim(pads=lambda: 0 if sim.model.pads_oe & 3 else 3, spi=spi)
    programs = assemble(source)
    load_device(sim.host, programs, image, SERIAL, STATUS)
    return sim, Controller(sim.host, programs)


def judge(sim):
    assert all(o & e & 3 == 0 for o, e in zip(sim.out, sim.oe))
    # Both inputs see the resolved wire, one sample per chip clock.
    wire = [level & 1 for level in sim.inp]
    lines = decode(wire, HZ, "sdq:sdq=0:bitrate=14286", "sdq=break:byte")
    print(" ".join(lines))
    return lines


def expected(data, abort=False):
    init = ["Break", "Break"]
    return init + [f"Byte: 0x{b:02x}" for b in data] + (init if abort else [])


def pulses(sim):
    """Low intervals on the wire, retaining the two individual drive times."""
    low = []
    for t, oe in enumerate(sim.oe):
        if oe and (not t or not sim.oe[t - 1]):
            start = t
        if not oe and t and sim.oe[t - 1]:
            drive = sim.oe[start:t]
            master = sum(v & 1 for v in drive)
            target = sum(v >> 1 & 1 for v in drive)
            low.append((start, t, master, target))
    return low


def check(sim, sent, read_slots, abort=False):
    assert judge(sim) == expected(sent, abort)
    low = pulses(sim)
    assert len(low) == 2 + 8 * len(sent) + 2 * abort
    for reset, presence in [(low[0], low[1])] + ([(low[-2], low[-1])] if abort else []):
        # Mid-read, the device may already be extending a zero when
        # the controller keeps the wire low to signal a reset.
        assert reset[2] == reset[1] - reset[0] == 500 * US
        assert reset[3] in (0, 48 * US)
        assert 15 * US <= presence[0] - reset[1] <= 60 * US
        assert presence[2:] == (0, 160 * US)
    assert low[2][0] - low[0][1] >= 480 * US
    prev = None
    for k, b in enumerate(sent):
        for bit in range(8):
            start, end, master, target = low[2 + 8 * k + bit]
            high = (b >> bit) & 1
            if prev:
                assert start - prev[1] >= 5 * US
                if bit:
                    assert start - prev[0] == 70 * US
            if k in read_slots:
                assert master == 6 * US
                if high:
                    assert target == 0
                else:
                    assert target == 48 * US
                    assert 17 * US <= end - start <= 60 * US
            else:
                assert (master, target) == ((6 if high else 62) * US, 0)
            prev = start, end


def checked(data):
    return data + bytes([crc8(data)])


rng = random.Random(SEED)
CASES = [(rng.randbytes(128), rng.randbytes(8)) for _ in range(3)]


@pytest.mark.parametrize("index", range(3))
def test_field(index):
    image, _ = CASES[index]
    start = 120 + index
    sim, bus = bench(image, spi=index == 0)
    assert bus.memory(start) == image[start:]
    sent = b"\xcc" + checked(bytes([0xF0, start, 0])) + checked(image[start:])
    check(sim, sent, range(4, len(sent)))


@pytest.mark.parametrize("index", range(3))
def test_write_buffer(index):
    image, block = CASES[index]
    start = (0, 56, 120)[index]
    sim, bus = bench(image)
    bus.stage_memory(start, block)
    assert bytes(reversed(sim.host.store_read(736, 8))) == block
    sent = b"\xcc" + checked(bytes([0x0F, start, 0])) + checked(block)
    check(sim, sent, {4, 13}, abort=True)


def test_page_boundary():
    image, _ = CASES[0]
    sim, bus = bench(image)
    assert bus.memory(95, page_crc=True) == image[95:]
    sent = b"\xcc" + checked(b"\xc3\x5f\0") + checked(image[95:96]) + checked(image[96:])
    check(sim, sent, range(4, len(sent)))


def test_status():
    sim, bus = bench(CASES[1][0])
    assert bus.status(2) == STATUS[2:]
    sent = b"\xcc" + checked(b"\xaa\x02\0") + checked(STATUS[2:])
    check(sim, sent, range(4, len(sent)))


def test_write_status_buffer():
    sim, bus = bench(CASES[1][0])
    bus.stage_status(4, 0xFD)
    assert sim.host.store_read(736, 1) == [0xFD]
    check(sim, b"\xcc" + checked(b"\x55\x04\0\xfd"), {5}, abort=True)


def test_rom():
    sim, bus = bench(CASES[2][0])
    assert bus.rom() == b"\x09" + SERIAL
    check(sim, b"\x33" + checked(b"\x09" + SERIAL), range(1, 9))


def test_profile_and_bad_program():
    good = b"\xcc\x99\x55"
    sim, bus = bench(CASES[0][0])
    assert bus.profile() == 0x55
    check(sim, good, {2})

    # Change one PIO instruction, swapping the device's zero and one.
    bad = SOURCE.replace("mov pindirs, !x", "mov pindirs, x", 1)
    sim, bus = bench(CASES[0][0], bad)
    assert bus.profile() == 0xAA
    observed = judge(sim)
    assert observed != expected(good)
    assert observed == expected(b"\xcc\x99\xaa")


def test_absent_device():
    sim = Sim(pads=lambda: 0 if sim.model.pads_oe & 1 else 1)
    bus = Controller(sim.host, assemble(SOURCE))
    with pytest.raises(OSError, match="presence"):
        bus.reset()


def test_bad_header_crc_resets_before_data():
    # Invert the CRC reply to an otherwise valid memory request.
    bad = SOURCE.replace("mov pindirs, !x", "mov pindirs, x", 1)
    sim, bus = bench(CASES[0][0], bad)
    with pytest.raises(OSError, match="CRC mismatch"):
        bus.memory(120)
    header = b"\xf0\x78\0"
    sent = b"\xcc" + header + bytes([crc8(header) ^ 0xFF])
    check(sim, sent, {4}, abort=True)
