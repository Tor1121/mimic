"""Run from the repository with sigrok-cli and the pinned decoder (REPORT.md)."""
from pathlib import Path
import random
import sys
import zlib

import pytest

HERE = Path(__file__).resolve().parent
SW = HERE.parents[3] / "sw"
sys.path[:0] = [str(SW), str(SW / "tests"), str(HERE)]
from mimic.asm import assemble
from mimic.sim import Sim
from sigrok import decode
from driver import CLOCK, CODES, EOP, ORDERS, RESET, Port

SOURCE = (HERE / "usb_power_delivery.pio").read_text()
PROGRAMS = assemble(SOURCE)
NOMINAL = 300_000


class Bench:
    """High bias, with both external traffic and our own drive visible at CC."""
    def __init__(self, rate=NOMINAL, spi=False, programs=PROGRAMS):
        self.peer = iter(())
        self.sim = Sim(pads=self.pads, spi=spi)
        self.port = Port(self.sim.host, programs, rate=rate)
        self.rate = rate

    def pads(self):
        level = next(self.peer, 1)
        if self.sim.oe and self.sim.oe[-1] & 1:
            return self.sim.out[-1] & 1
        return level

    def record(self, start):
        self.port.finish()
        self.sim.run(2400)
        assert self.sim.host.rx_empty(2)  # no local echo
        return self.sim.line(0)[start:], self.sim.oe[start:]

    def send(self, data, order="SOP"):
        start = len(self.sim.out)
        self.port.send(data, order)
        return self.record(start)


def judge(wave, fields="sop:header:src:snk:data:crc:eop:warning"):
    lines = decode(wave, CLOCK, "usb_power_delivery:cc1=0:fulltext=yes",
                   "usb_power_delivery=" + fields, channels=1)
    print(*lines, sep=" | ")
    return lines


def expected(data, kind, order="SOP"):
    h = int.from_bytes(data[:2], "little")
    role = "SRC" if h & 256 else "SNK"
    parts = [order, f"H:{h:04x}", f"(r2) {role}[{(h >> 9) & 7}]: {kind}"]
    for i in range(len(data) // 4):
        obj = int.from_bytes(data[2 + 4*i:6 + 4*i], "little")
        parts.append(f"[{i}]{obj:08x}")
    return parts + [f"CRC:{zlib.crc32(data):08x}", "EOP"]


def check_edges(capture, data, rate, order="SOP"):
    """Check every transition including the last one and the OE interval."""
    wave, oe = capture
    start = oe.index(1)
    release = oe.index(0, start)
    assert not any(oe[release:])
    assert start >= 1000 and wave[start] == 0
    symbols = list(ORDERS[order])
    if order not in RESET:
        for b in data + zlib.crc32(data).to_bytes(4, "little"):
            symbols.extend((CODES[b & 15], CODES[b >> 4]))
        symbols.append(EOP)
    bits = [0, 1] * 32 + [(v >> k) & 1 for v in symbols for k in range(5)]
    half = round(CLOCK * 256 / (16 * rate)) / 32
    times = [i for i in range(start, release) if wave[i] != wave[i - 1]]
    boundaries = []
    j = 0
    for i, bit in enumerate(bits):
        boundaries.append(times[j])
        assert abs(times[j] - start - 2*i*half) < 1
        j += 1
        if bit:
            assert abs(times[j] - start - (2*i + 1)*half) < 1
            j += 1
    end = times[j]
    boundaries.append(end)
    assert abs(end - start - 2*len(bits)*half) < 1
    if wave[end]:
        j += 1
        assert abs(times[j] - end - 2*half) < 1
    assert len(times) == j + 1 and wave[times[j]] == 0
    assert release - times[j] >= 40 and release - end <= 920
    ref = boundaries[64] - boundaries[32]
    for i in range(64, len(boundaries)):
        span = boundaries[i] - boundaries[i - 32]
        assert 270_000 <= 32 * CLOCK / span <= 330_000
        assert abs(ref / span - 1) < 0.0025
    return end


def contents():
    # Independent Source Capabilities advertisements, fixed PDOs in
    # increasing voltage order from vSafe5V. Tables 6-1, 6-3, 6-6.
    rng = random.Random(71)
    for n, rate in [(1, 270_100), (3, NOMINAL), (7, 329_897)]:
        header = n << 12 | rng.randrange(8) << 9 | 0x161
        data = header.to_bytes(2, "little")
        for volts in (5, 6, 9, 10, 12, 15, 20)[:n]:
            pdo = (volts * 20 << 10) | rng.randrange(50, 301)
            data += pdo.to_bytes(4, "little")
        yield rate, data


def test_source_and_answer():
    sink = Bench(spi=True)  # actual transaction costs at 5 MHz
    tails = set()
    for rate, data in contents():
        source = Bench(rate)
        capture = source.send(data)
        end = check_edges(capture, data, rate)
        wave, _ = capture
        tails.add(wave[end])
        assert judge(wave) == expected(data, "SOURCE CAP")

        sink.port.arm_goodcrc()
        start = len(sink.sim.out)
        sink.peer = iter(wave)
        order, received = sink.port.receive()
        assert (order, received) == ("SOP", data)
        sink.port.acknowledge(received)
        both, oe = sink.record(start)
        reply = bytes([0x41, data[1] & 14])
        gap = oe.index(1) - end
        print(f"GoodCRC gap {gap} clocks")
        assert gap >= 1000 and gap + 134 <= 7800  # 25 us gap, first UI done by 195 us
        assert both[:end+1] == wave[:end+1]
        reply_end = check_edges((both, oe), reply, NOMINAL)
        assert judge(both) == expected(data, "SOURCE CAP") + expected(reply, "GOOD CRC")
        tails.add(both[reply_end])
        source.peer = iter(both[len(wave):])
        assert source.port.receive() == ("SOP", reply)
    assert tails == {0, 1}


def test_cable_and_resets():
    tx, rx = Bench(), Bench()
    for order in ("SOP'", "SOP''", *RESET):
        # Discover Identity, structured VDM, PD SID (tables 6-19 and 6-21).
        data = b"" if order in RESET else bytes.fromhex("4f10 018000ff")
        capture = tx.send(data, order)
        check_edges(capture, data, NOMINAL, order)
        wave, _ = capture
        rx.peer = iter(wave)
        assert rx.port.receive() == (order, data)
        if order in RESET:
            lines = judge(wave, "text:warning")
            assert len(lines) == 1
            assert lines[0].endswith("HRST" if order == "Hard Reset" else "CRST")
        else:
            label = "SOP'" if order == "SOP'" else 'SOP"'
            assert judge(wave) == expected(data, "VDM", label)


def test_bad_program():
    # Only one-bit OUT clocks the CRC. This keeps the payload intact
    # and breaks the checksum on the chip, before the waveform exists.
    wrong = SOURCE.replace("feed:\n    out null, 1", "feed:\n    out null, 2")
    assert wrong != SOURCE
    tx, rx = Bench(programs=assemble(wrong)), Bench()
    _, data = next(contents())
    wave, _ = tx.send(data)
    lines = judge(wave)
    good = expected(data, "SOURCE CAP")
    assert lines != good and lines[:4] == good[:4]
    assert f"Bad CRC 00000000 != {zlib.crc32(data):08x}" in lines
    rx.peer = iter(wave)
    with pytest.raises(ValueError, match="CRC"):
        rx.port.receive()
    assert not any(rx.sim.oe)


def test_busy_cc_discards_then_recovers():
    tx = Bench()
    tx.peer = iter([0] * 5000)
    tx.port.send(bytes.fromhex("6501"))  # Ping
    with pytest.raises(RuntimeError, match="busy"):
        tx.port.finish()
    assert not any(tx.sim.oe)
    tx.sim.run(6000)
    wave, _ = tx.send(bytes.fromhex("6501"))
    assert judge(wave) == expected(bytes.fromhex("6501"), "PING")


def test_lost_first_edge():
    # Hide the first low UI from the receiver. The first falling edge
    # left in the capture is now the midpoint of preamble bit 1.
    rate, data = next(contents())
    wave, _ = Bench(rate).send(data)
    first = wave.index(0)
    rise = wave.index(1, first)
    rx = Bench()
    rx.peer = iter([1] * rise + wave[rise:])
    assert rx.port.receive() == ("SOP", data)
