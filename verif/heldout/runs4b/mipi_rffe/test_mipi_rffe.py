"""Round 4B. Each decoder invocation receives a whole, unedited Sim trace."""

import hashlib
import os
from pathlib import Path
import subprocess

import pytest

from mimic.asm import assemble_one
from mimic.sim import Sim

from driver import PROGRAMS, SOURCE, start_master, start_slave, write_register

USID, REGISTER = 5, 0x12
RATE = 40_000_000
HALF = 10


def seeded_bytes():
    values = []
    i = 0
    while len(values) < 3:
        digest = hashlib.sha256(f"4b:mipi_rffe:{i}".encode()).digest()
        value = int.from_bytes(digest, "big") % 256
        if value not in values:
            values.append(value)
        i += 1
    return values


def master_trace(value, mutant):
    program = PROGRAMS["rffe_master"]
    if mutant:
        # Invert the remaining OSR after command parity. Same TX word and timing.
        changed = SOURCE.replace("    nop ", "    mov osr, !osr ", 1)
        program = assemble_one(changed, "rffe_master")
        assert program.instructions != PROGRAMS["rffe_master"].instructions
    sim = Sim(spi=True)
    start_master(sim.host, program)
    write_register(sim.host, USID, REGISTER, value)
    sim.run(550)
    # The write peer is high-Z. Undriven lines resolve low.
    pads = bytes(c | d << 1 for c, d in zip(sim.line(0), sim.line(1)))
    assert len(pads) == len(sim.oe) == sim.model.cycle
    return pads, sim.oe


def decode(pads, oe, value, mutant):
    root = Path(os.environ["CAPTURE_DIR"])
    case = root / ("mutant" if mutant else "master") / f"{value:02x}"
    case.mkdir(parents=True, exist_ok=True)
    samples = case / "samples.bin"
    samples.write_bytes(pads)
    (case / "oe.bin").write_bytes(bytes(oe))
    command = [root / "capture4", os.environ["DECODERS"], "mipi_rffe", "mipi_rffe", str(RATE)]
    with samples.open("rb") as stream:
        result = subprocess.run(command, stdin=stream, capture_output=True, timeout=30)
    (case / "annotations.tsv").write_bytes(result.stdout)
    (case / "stderr.txt").write_bytes(result.stderr)
    result.check_returncode()
    return result.stdout.decode().splitlines()


def check_pads(pads, oe, expected):
    """Sample on falls, independently of DSView. Also check every intervening tick."""
    start = pads.index(2)  # SSC rising, both pads were low
    first = start + 2 * HALF
    park = first + 22 * 2 * HALF
    release = park + HALF
    assert start >= 2 * HALF and len(pads) >= release + 2 * HALF
    assert not any(pads[:start])
    assert pads[start:first] == bytes([2]) * HALF + bytes(HALF)
    assert pads[park:release] == bytes([1]) * HALF
    assert not any(pads[release:])

    # SCLK becomes an output during setup. SDATA is owned only for the write.
    enable = oe.index(1)
    take = start - HALF
    assert enable < take
    assert not any(oe[:enable])
    assert all(e == 1 for e in oe[enable:take])
    assert all(e == 3 for e in oe[take:release])
    assert all(e == 1 for e in oe[release:])

    bits = []
    for rise in range(first, park, 2 * HALF):
        fall = rise + HALF
        level = pads[fall] & 2
        assert pads[rise:fall] == bytes([1 | level]) * HALF
        assert pads[fall:fall + HALF] == bytes([level]) * HALF
        bits.append(level >> 1)
    command, data = bits[:13], bits[13:]
    assert sum(command) % 2 == sum(data) % 2 == 1
    assert command[:4] == [0, 1, 0, 1]
    assert command[4:7] == [0, 1, 0]
    assert command[7:12] == [1, 0, 0, 1, 0]
    assert data[:8] == [int(b) for b in f"{expected:08b}"]
    return start, command[-1], data[-1]


def decoder_byte(lines, start, cp, dp):
    """Require exactly one ordinary write and locate its data by class and interval."""
    rows = [line.split("\t") for line in lines]
    boundaries = [0, 2, 10, 16, 26, 28, 44, 46, 47]
    times = [start + h * HALF for h in boundaries]
    assert [(int(r[0]), int(r[1])) for r in rows] == list(zip(times, times[1:]))
    assert [int(r[2]) for r in rows] == [0, 1, 6, 11, 10, 13, 10, 12]
    assert [r[3] for r in rows[:5]] == [
        "Sequence Start Condition", f"Slave Address[3:0]: {USID:02X}",
        "Register Write", f"Address[4:0]: {REGISTER:02X}", f"Parity: {cp}",
    ]
    assert rows[6][3] == f"Parity: {dp}"
    assert rows[7][4] == "BP"
    field, number = rows[5][3].split(": ")
    assert field == "Data [7:0]"
    assert rows[5][4:] == [f"DATA[7:0]: {number}", number]
    return int(number, 16)


def compare_data(reading, requested):
    assert reading == requested, f"DSView data {reading:02X} != requested {requested:02X}"


@pytest.fixture(scope="module", params=seeded_bytes())
def transaction(request):
    value = request.param
    return value, master_trace(value, False)


def test_master(transaction):
    value, (pads, oe) = transaction
    lines = decode(pads, oe, value, False)
    reading = decoder_byte(lines, *check_pads(pads, oe, value))
    compare_data(reading, value)


@pytest.mark.parametrize("value", seeded_bytes())
def test_wrong_program(value):
    pads, oe = master_trace(value, True)
    lines = decode(pads, oe, value, True)
    reading = decoder_byte(lines, *check_pads(pads, oe, value ^ 0xFF))
    assert reading == value ^ 0xFF
    with pytest.raises(AssertionError, match="DSView data"):
        compare_data(reading, value)


def test_opposite_role(transaction):
    value, (pads, _) = transaction
    slave = Sim()
    start_slave(slave.host, USID)
    # The remote master is the original Sim, at exactly one sample per tick.
    begin = len(slave.out)
    for sample in pads:
        slave.pads_in = sample
        slave.run(1)
    assert not any(slave.oe)
    assert bytes(slave.inp[begin:]) == pads
    expected = [0] * 32
    expected[REGISTER] = value
    assert slave.host.store_read(0, 32) == expected
