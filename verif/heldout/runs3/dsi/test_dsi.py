"""Run from the repository root with the pinned SIGROKDECODE_DIR."""
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SW = HERE.parents[3] / "sw"
sys.path[:0] = [str(HERE), str(SW), str(SW / "tests")]

from driver import DsiFeedback, DsiRx, DsiTx
from mimic.asm import assemble
from mimic.sim import Sim
from sigrok import decode

SOURCE = (HERE / "dsi.pio").read_text()
HZ = 40_000_000
PIN = 4
SENT = random.Random(1200).sample(range(256), 3)


def frame(value):
    """Section 4.2, one entry per transmission bit."""
    cells = [1]
    for shift in range(7, -1, -1):
        cells.extend((1, 0) if value & (1 << shift) else (0, 1))
    return cells + [0] * 4


def judge(wave, hz):
    annotations = decode(wave, hz, "dsi:dsi=0:polarity=active-high", "dsi=raw-vals", channels=1)
    if len(annotations) <= 10:
        print("sigrok", annotations)
    return [int(line.removeprefix("Data: "), 16) for line in annotations if line.startswith("Data: ")]


def capture(source):
    # Feed the driven pad back to the input synchronizer on the next clock.
    sim = Sim(spi=True, pads=lambda: sim.out[-1] & (1 << PIN) if sim.out else 0)
    programs = assemble(source)
    rx = DsiRx(sim.host, 1, programs["dsi_rx"], PIN)
    tx = DsiTx(sim.host, 0, programs["dsi_tx"], PIN)
    for level in SENT:
        tx.send(level)
    sim.run(HZ * 80 // 1000)
    wave = sim.line(PIN)
    return wave, judge(wave, HZ), rx.poll()


def test_all_dim_values():
    # Fewer chip clocks per cell for the sweep. Keep the same wire rate.
    sim = Sim()
    hz = 48_000
    tx = DsiTx(sim.host, 0, assemble(SOURCE)["dsi_tx"], PIN, hz)
    for level in range(256):
        tx.send(level)
    sim.run(hz // 4)  # finish the last byte in flight and the eight queued
    assert judge(sim.line(PIN), hz) == list(range(256))


def test_commands():
    wave, decoded, received = capture(SOURCE)
    assert decoded == SENT
    assert received == SENT

    # Check every edge, including the absence of extras in stops and idle.
    # Queued starts are 21 cells plus 6.25 cells of settling apart.
    edges = [i for i in range(1, len(wave)) if wave[i] != wave[i - 1]]
    assert wave[0] == wave[-1] == 0
    expected = []
    for index, level in enumerate(SENT):
        cells = frame(level)
        for cell, bit in enumerate(cells):
            if cell == 0 or bit != cells[cell - 1]:
                expected.append((index * 27.25 + cell) * HZ / 1200)
    assert len(edges) == len(expected)
    assert all(abs(edge - edges[0] - offset) <= 2 for edge, offset in zip(edges, expected))
    assert len(wave) - edges[0] >= (2 * 27.25 + 21) * HZ / 1200


def test_short_frames_rejected():
    # Use up the same eight OSR bits in four passes. There are real pulses
    # on the pad but only four Manchester pairs, so no dim value is valid.
    assert SOURCE.count("out x, 1") == 1
    wave, decoded, received = capture(SOURCE.replace("out x, 1", "out x, 2"))
    assert any(wave)
    assert decoded == []
    assert received == []


def test_receiver():
    # An independent source. Use a lower model clock for these cases,
    # still 16 RX ticks per nominal cell, five chip clocks per RX tick.
    sim = Sim()
    rx = DsiRx(sim.host, 0, assemble(SOURCE)["dsi_rx"], PIN, 96_000)

    def drive(cells, width=80):
        for bit in cells:
            sim.pads_in = bit << PIN
            sim.run(width)
        sim.pads_in = 0
        sim.run(501)  # over 5 ms and not an integral number of RX ticks

    for width in (72, 80, 88):  # -10%, nominal, +10%
        for level in (0, 1, 128, 255, 0x55, 0xAA):
            drive(frame(level), width)
            assert rx.poll() == [level], (width, level)

    # Runt start, both kinds of missing midpoint, then each stop high.
    sim.pads_in = 1 << PIN
    sim.run(20)
    drive([0] * 10)
    for bit in (0, 1):
        bad = frame(0xA5)
        bad[7:9] = [bit, bit]
        drive(bad)
    for stop in range(17, 21):
        bad = frame(0x55)
        bad[stop] = 1
        drive(bad)
    drive(frame(42))
    assert rx.poll() == [42]


def test_feedback():
    # Logic only. Test 2 Hz at a lower chip clock to keep the trace short.
    prog = assemble(SOURCE)["dsi_feedback"]
    sink = 5
    for mode, hz, period in (("one4all", HZ, 24_000), ("pc_a", HZ, 34_000),
                             ("excel_dc", 4096, 2048), ("excel_ac", HZ, 0)):
        sim = Sim()
        DsiFeedback(sim.host, 2, prog, PIN, sink, mode, hz)
        sim.run(100)
        sim.pads_in = 1 << PIN
        sim.run(2 * period + 1000)
        sim.pads_in = 0
        sim.run(1000)
        wave = sim.line(sink)
        assert not any(wave[:100]) and wave[-1] == 0
        edges = [i for i in range(1, len(wave)) if wave[i] != wave[i - 1]]
        if period:
            assert len(edges) >= 5
            assert [b - a for a, b in zip(edges, edges[1:5])] == [period // 2] * 4
        else:
            assert len(edges) == 2 and edges[1] - edges[0] == 1000
