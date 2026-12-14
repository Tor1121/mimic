"""Run with pytest and the pinned sigrok decoder (see REPORT.md)."""

from pathlib import Path
import random
import sys

import pytest

HERE = Path(__file__).resolve().parent
SW = HERE.parents[3] / "sw"
sys.path[:0] = [str(HERE), str(SW), str(SW / "tests")]

from driver import arm_receiver, receive, transmit
from mimic import isa
from mimic.asm import assemble
from mimic.sim import Sim
from sigrok import decode

SOURCE = (HERE / "miller.pio").read_text()
PROGRAMS = assemble(SOURCE)
CLOCK = 40_000_000
BAUD = 10_000_000
TX, RX = 12, 13
FIGURE = b"\x2d"  # Figure 20 shows 00101101, starting high.
SEED = 808


def contents():
    rng = random.Random(SEED)
    return [rng.randbytes(n) for n in (4, 8, 12)]


def bits(data):
    return "".join(f"{byte:08b}" for byte in data)


def capture(data, tx=PROGRAMS["miller_tx"], listen=False, spi=False):
    # A wire from output 12 to input 13. Neither the host nor the bench
    # computes any signal level from the data.
    def pads():
        return ((sim.out[-1] >> TX) & 1) << RX if sim.out else 0

    sim = Sim(spi=spi, pads=pads)
    if listen:
        arm_receiver(sim.host, PROGRAMS["miller_rx"], len(data), pin=RX, baud=BAUD)
    transmit(sim.host, tx, data, pin=TX, baud=BAUD)
    sim.run(32 * len(data) + 64)
    wave = sim.wave(TX)
    # Exclude the pad's reset-low period. Keep the entire high idle before
    # the burst, the burst itself and the final held level.
    return wave[wave.index(1):], sim


def check_edges(wave, data):
    # Section 8.3 states the zero rule in terms of the *following* bit.
    stream = bits(data)
    expected = []
    for i, bit in enumerate(stream):
        if bit == "1":
            expected.append(4 * i + 2)
        elif stream[i + 1:i + 2] == "0":
            expected.append(4 * i + 4)
    edges = [i for i in range(1, len(wave)) if wave[i] != wave[i - 1]]
    start = edges[0] - expected[0]
    assert start >= 0 and start + 4 * len(stream) <= len(wave)
    assert [e - start for e in edges] == expected


def judge(wave):
    lines = decode(wave, CLOCK, f"miller:data=0:baudrate={BAUD}:edge=either",
                   "miller=bitstring", channels=1)
    print("sigrok", lines)
    return [line.replace(" ", "") for line in lines]


@pytest.mark.parametrize("payload", contents(), ids=bytes.hex)
def test_miller(payload):
    # The first 00 gives a boundary for synchronization. The final 00
    # gives a real edge at the start of the last zero, even after a one.
    data = FIGURE + payload + b"\x00"
    wave, sim = capture(data, listen=True, spi=True)
    check_edges(wave, data)
    # sigrok starts on the first edge (start of the second prefix bit).
    # Require one complete string, including all payload and trailer bits.
    assert judge(wave) == [bits(FIGURE)[1:] + bits(payload) + "00000000"]
    assert receive(sim.host, len(data)) == data


def test_bad_program():
    # When low between zeros, send a one instead of the second zero.
    # This leaves the Figure 20 prefix intact (its only 00 falls).
    broken = assemble(SOURCE)["miller_tx"]
    broken.instructions[broken.symbols["rise"]] = isa.encode_jmp(
        isa.JMP_ALWAYS, broken.symbols["after_one_high"], ds=1)
    payload = contents()[0]
    data = FIGURE + payload + b"\x00"
    wave, _ = capture(data, tx=broken, listen=True, spi=True)
    result, = judge(wave)
    assert result.startswith(bits(FIGURE)[1:])
    assert result[7:7 + len(payload) * 8] != bits(payload)
    with pytest.raises(AssertionError):
        check_edges(wave, data)


def test_figure_20():
    # Half-bit levels read directly from the DM trace in the figure.
    wave, _ = capture(FIGURE)
    start = wave.index(0) - 4
    assert wave[start:start + 32] == [int(v) for v in "1100011110011110" for _ in range(2)]


def test_all_byte_values():
    # Cross FIFO word boundaries and finish on a one, where the final
    # stalled OUT must still apply its side-set.
    data = FIGURE + bytes(range(256))
    wave, sim = capture(data, listen=True)
    check_edges(wave, data)
    assert receive(sim.host, len(data)) == data
