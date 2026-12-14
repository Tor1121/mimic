"""Run from the repository root with the pinned SIGROKDECODE_DIR (REPORT.md)."""
import random
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
SW = HERE.parents[3] / "sw"
sys.path[:0] = [str(HERE), str(SW), str(SW / "tests")]

from driver import LfastTx, PingSlave
from mimic import regs
from mimic.asm import assemble
from mimic.sim import Sim
from sigrok import decode

SOURCE = (HERE / "lfast.pio").read_text()
CLK = 40_000_000
TX, REPLY, REF = 12, 13, 14
HEADER = 0x01  # test assumption, AN5134 does not assign the header bits
# AN5134 Table 12 steps 9, 14, 20, 24, 27. Values are individual stimuli,
# not an attempt to run the device initialization sequence in random order.
COMMANDS = {
    0x31: "Enable slave interface transmitter",
    0x00: "PING",
    0x02: "Slave interface clock multiplier start",
    0x80: "Use 320 MBaud for S->M",
    0x10: "Use 320 MBaud for M->S",
}
DRAW = random.Random(0x5134).sample(list(COMMANDS), 3)


def fields(wave):
    annotations = "lfast=sync:header_pl_size:header_ch_type:header_cts:ctrl_data:payload:sleep:warning"
    return decode(wave, CLK, "lfast:data=0", annotations, channels=1)


def expected(commands):
    lines = []
    for value in commands:
        lines += ["Sync OK", "8 bit", "Interface Control / PING", "1",
                  COMMANDS[value], "LVDS sleep mode request"]
    return lines


def bits(header, payload):
    # Section 2 and Figure 2, independently of the driver's packing.
    return "1010100001001011" + f"{header:08b}" + "".join(f"{b:08b}" for b in payload) + "1"


def samples(header, payload):
    return [int(bit) for bit in bits(header, payload) for _ in range(8)]


def check_wire(wave, frames):
    # Include every hold cycle, the stop and all idle time on either side.
    start = wave.index(1)
    assert start >= 8
    packet = []
    for header, payload in frames:
        if packet:
            packet.extend([0] * 37)  # idle SET [31], PULL, OUT X [3]
        packet.extend(samples(header, payload))
    tail = len(wave) - start - len(packet)
    assert tail >= 8
    assert wave == [0] * start + packet + [0] * tail


def controls(commands):
    return [(HEADER, bytes([v])) for v in commands]


def transmit(frames, source=SOURCE, spi=False):
    bench = Sim(spi=spi)
    sender = LfastTx(bench.host, assemble(source), pin=TX)
    bench.run(128)
    sender.send(frames)
    bench.run(256 + sum(8 * (25 + 8 * len(data)) + 40 for _, data in frames))
    return bench.wave(TX)


def test_three_seeded_controls_over_spi():
    frames = controls(DRAW)
    wave = transmit(frames, spi=True)
    check_wire(wave, frames)
    assert fields(wave) == expected(DRAW)
    decoded = decode(wave, CLK, "lfast:data=0", "lfast=bit", channels=1)
    assert "".join(decoded) == "".join(bits(h, data) for h, data in frames)


def test_all_control_values():
    frames = controls(COMMANDS)
    wave = transmit(frames)
    check_wire(wave, frames)
    assert fields(wave) == expected(COMMANDS)


@pytest.mark.parametrize("old,wrong", [
    ("set pins, 1 [7]", "set pins, 0 [7]"),  # violate the specified stop
    ("out x, 16 [3]", "out null, 16\n    set x, 23 [2]"),  # omit payload
])
def test_wrong_program_rejected(old, wrong):
    frames = controls(DRAW)
    wave = transmit(frames, SOURCE.replace(old, wrong, 1))
    result = fields(wave)
    assert "Sync OK" in result
    assert result != expected(DRAW)
    with pytest.raises(AssertionError):
        check_wire(wave, frames)


def test_opaque_payload_lengths_and_partial_words():
    # Exercise the serializer at all Figure 2 sizes. Random header and body
    # bytes here make no claim about valid channel assignments or SIPI CRC.
    rng = random.Random(5134)
    frames = [(rng.randrange(256), rng.randbytes(n)) for n in (4, 8, 12, 36)]
    frames += [(0, b"\x31"), (HEADER, b"\x00")]
    check_wire(transmit(frames), frames)


def test_automatic_ping_reply():
    bench = Sim()
    bench.host.bus.write(regs.SYSCFG, 1 << regs.SYSCFG_LOOPBACK_LSB)
    programs = assemble(SOURCE)
    sender = LfastTx(bench.host, programs, pin=TX)
    slave = PingSlave(bench.host, programs, HEADER, HEADER, 0, rx=TX, tx=REPLY, refclk=REF)
    bench.run(128)
    commands = [0x31, 0, 2, 0]
    sender.send(controls(commands))
    bench.run(2000)
    assert slave.received() == [(HEADER, v) for v in commands]
    request, reply = bench.wave(TX), bench.wave(REPLY)
    assert fields(request) == expected(commands)
    assert fields(reply) == expected([0, 0])
    clock = bench.wave(REF)[request.index(1):]
    assert all(a != b for a, b in zip(clock, clock[1:]))
    # The two replies must follow the two ping requests, including their stops.
    expected_wave = [0] * len(reply)
    ping = samples(HEADER, b"\x00")
    for i in (1, 3):
        start = request.index(1) + (len(ping) + 37) * i + len(ping) + 7
        expected_wave[start:start + len(ping)] = ping
    assert reply == expected_wave


def test_slave_ignores_bad_sync_other_header_and_low_stop():
    bench = Sim()
    slave = PingSlave(bench.host, assemble(SOURCE), HEADER, HEADER, 0)
    good = samples(HEADER, b"\x00")
    for frame in (good[:16] + [0] * 8 + good[24:], samples(0, b"\x00"), good[:-8] + [0] * 8, good):
        for bit in [0] * 80 + frame:
            bench.pads_in = bit << TX
            bench.run(1)
    bench.pads_in = 0
    bench.run(512)
    assert slave.received() == [(0, 0), (HEADER, 0)]
    assert fields(bench.wave(REPLY)) == expected([0])
