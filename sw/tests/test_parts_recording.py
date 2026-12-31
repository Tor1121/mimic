"""The judge of the logic analyser recordings (sw/pc/parts_recording.py),
before there is a real one. The recordings here come from the model of the
chip with models of the parts, written by sigrok-cli as PulseView would. A
good one has to pass, and one with a fault in it has to fail for that fault."""
import random
import re
import subprocess
import sys

import pytest

import sigrok
from parts_desk import SW, CanAdapter, Ds18b20, LedAndReceiver, Pair, crc8
from test_parts import IR_CLK, can_desk, key, modbus_run, pico_examples, remote, sensor_and_pico  # noqa: F401
from test_modbus import crc16

sys.path.insert(0, str(SW / "pc"))
import parts_recording as judge     # noqa: E402

pytestmark = pytest.mark.skipif(not sigrok.HAVE, reason="sigrok-cli is not installed")


def tap(monkeypatch, part, wires):
    """Keep what a part's wires were on every clock."""
    samples, inner = [], part.pads

    def pads(self):
        levels = inner(self)
        samples.append(wires(self, levels))
        return levels
    monkeypatch.setattr(part, "pads", pads)
    return samples


def session(tmp_path, samples, rate):
    raw, out = tmp_path / "wires.bin", tmp_path / "wires.sr"
    raw.write_bytes(bytes(samples))
    subprocess.run(["sigrok-cli", "-I", "binary:numchannels=8:samplerate=%d" % rate, "-i", str(raw), "-o", str(out)],
                   check=True)
    return out


def judged(name, path, **options):
    lines = []
    ok = judge.verdict(name, path, log=lines.append, **options)
    assert lines[-1].startswith("sha256 ") and lines[0].startswith("PASS " if ok else "FAIL ")
    return ok, lines[0]


# ---- DS18B20 ------------------------------------------------------------------------

def slots(data):
    """Bytes on a 1-Wire bus, a sample a microsecond."""
    return [v for byte in data for k in range(8) for v in ([0] * 6 + [1] * 64 if byte >> k & 1 else [0] * 60 + [1] * 10)]


def second_reader(rom, pad):
    """The Pico picks the sensor by its number and reads it."""
    reset = [0] * 480 + [1] * 30 + [0] * 120 + [1] * 410
    return reset + slots(b"\x55" + rom + b"\xbe" + pad) + [1] * 200


@pytest.fixture(scope="module")
def one_wire(pico_examples):        # noqa: F811
    """The wire during Mimic's reading, and during the search after it."""
    with pytest.MonkeyPatch.context() as patch:
        wire = tap(patch, Ds18b20, lambda part, levels: levels & 1)
        desk, wires = sensor_and_pico(patch)
        search, cut = wires["search"], []

        def marked():
            cut.append(len(wire))
            return search()
        assert desk.run("ds18b20", second=wires["second"], search=marked), desk.said
        return wire[:cut[0]], wire[cut[0]:], desk.part.rom


PAD = bytes([0x71, 0x01, 0x4B, 0x46, 0x7F, 0xFF, 0x0C, 0x10])
WARMER = bytes([0x79]) + PAD[1:]


def test_ds18b20(tmp_path, one_wire):
    first, last, rom = one_wire
    good = PAD + bytes([crc8(PAD)])
    ok, said = judged("ds18b20", session(tmp_path, first + second_reader(rom, good) + last, 1000000))
    assert ok and "2 readings of 23.0625 C" in said, said


@pytest.mark.parametrize("fault, says", [
    ("one reader", "1 readings of the temperature"),
    ("check byte", "a temperature with a wrong check byte"),
    ("another value", "the two readings differ: [23.0625, 23.5625]"),
    ("no search", "the search found nobody"),
    ("no sensor", "nobody answers a reset"),
])
def test_ds18b20_faults(tmp_path, one_wire, fault, says):
    first, last, rom = one_wire
    good = PAD + bytes([crc8(PAD)])
    middle = second_reader(rom, {"check byte": PAD + bytes([crc8(PAD) ^ 1]),
                                 "another value": WARMER + bytes([crc8(WARMER)])}.get(fault, good))
    wire = first + ([] if fault == "one reader" else middle) + ([] if fault == "no search" else last)
    if fault == "no sensor":
        wire = [1] * 1000 + [0] * 480 + [1] * 2000
    ok, said = judged("ds18b20", session(tmp_path, wire, 1000000))
    assert not ok and says in said, said


# ---- a remote control -------------------------------------------------------------------

def test_remote(tmp_path, monkeypatch, pico_examples):       # noqa: F811
    wire = tap(monkeypatch, LedAndReceiver, lambda part, levels: levels >> 12 & 1)
    assert remote(monkeypatch, [key(0x45), key(0x45), key(0x46), key(0x47)], keys=3)[0]
    path = session(tmp_path, wire, IR_CLK)
    assert judged("remote", path, keys=3) == (True, "PASS remote: keys 45 46 47")
    assert judged("remote", path) == (False, "FAIL remote: 3 different keys, there have to be 5")


# ---- CAN ---------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def can_wires():
    with pytest.MonkeyPatch.context() as patch:
        wires = tap(patch, CanAdapter, lambda part, levels: levels >> 4 & 3)
        desk = can_desk(patch)
        assert desk.run("can", bitrate=100000, frames=3), desk.said
    return wires


def test_can(tmp_path, can_wires):
    ok, said = judged("can", session(tmp_path, can_wires, 2400000), frames=3, bitrate=100000)
    assert ok and said == ("PASS can: 3 frames from Mimic, each acknowledged by the adapter, "
                           "and 3 answers acknowledged by Mimic")


def test_can_after_a_short_spike(tmp_path, can_wires):
    """Something pulls the bus low for a moment before the first frame."""
    path = session(tmp_path, [3] * 500 + [2] * 30 + [3] * 2400 + can_wires, 2400000)
    assert judged("can", path, frames=3, bitrate=100000)[0]
    changes = [n for n in range(1, len(can_wires)) if (can_wires[n] ^ can_wires[n - 1]) & 2]
    middle = changes[len(changes) // 2]                         # in the second message or its answer
    spoiled = can_wires[:middle] + [1] * 400 + can_wires[middle + 400:]
    ok, said = judged("can", session(tmp_path, spoiled, 2400000), frames=3, bitrate=100000)
    assert not ok


def test_can_faults(tmp_path, can_wires):
    path = session(tmp_path, can_wires, 2400000)
    ok, said = judged("can", path, frames=4, bitrate=100000)
    assert not ok and "frame 3 of Mimic: not in the recording" in said
    # The same bus, but on the transmit wire Mimic pulls low whenever the bus is low: it acknowledges itself.
    alone = [v & 2 | v >> 1 & 1 for v in can_wires]
    ok, said = judged("can", session(tmp_path, alone, 2400000), frames=3, bitrate=100000)
    assert not ok and "frame 0 of Mimic: acknowledged by Mimic" in said


def test_can_without_the_laptop(tmp_path, monkeypatch):
    wires = tap(monkeypatch, CanAdapter, lambda part, levels: levels >> 4 & 3)
    assert not can_desk(monkeypatch, reply=lambda i, d: None).run("can", bitrate=100000, frames=1, wait_ms=6)
    ok, said = judged("can", session(tmp_path, wires, 2400000), frames=1, bitrate=100000)
    assert not ok and "no right answer to frame 0" in said


# ---- Modbus -------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def modbus_wires():
    with pytest.MonkeyPatch.context() as patch:
        wires = tap(patch, Pair, lambda part, levels: (1 if part.out(2) is None else part.out(2)) | (levels >> 3 & 1) << 1
                    | (part.out(10) or 0) << 2)
        assert modbus_run(patch)[0]
    return wires


def test_modbus(tmp_path, modbus_wires):
    path = session(tmp_path, modbus_wires, 9600 * 32)
    assert judged("modbus", path, least=4) == (True, "PASS modbus: 4 requests of the laptop, every answer right")
    assert not judged("modbus", path)[0]                        # four are too few for the evening
    ok, said = judged("modbus", session(tmp_path, [v & 3 for v in modbus_wires], 9600 * 32), least=4)
    assert not ok and "driver off" in said


def uart(data, bit=32):
    return [v for byte in data for level in [0] + [byte >> k & 1 for k in range(8)] + [1] for v in [level] * bit]


def test_modbus_with_a_wrong_register(tmp_path):
    """Two good CRCs around an answer that is not what was written."""
    def frame(*body):
        return bytes(body) + crc16(bytes(body))
    value = random.Random(1).randrange(1, 256)
    wires = [7] * 2000
    for ask, answer in ((frame(0x11, 6, 0, 4, 0, value), frame(0x11, 6, 0, 4, 0, value)),
                        (frame(0x11, 3, 0, 4, 0, 1), frame(0x11, 3, 2, 0, value ^ 1))):
        wires += [1 | v << 1 for v in uart(ask)] + [3] * 1500 + [6 | v for v in uart(answer)] + [3] * 1500
    ok, said = judged("modbus", session(tmp_path, wires, 9600 * 32), least=2)
    assert not ok and "registers from 4 on: 00 %02x in place of 00 %02x" % (value ^ 1, value) in said


# ---- the file ---------------------------------------------------------------------------------

def test_what_is_no_recording(tmp_path):
    (tmp_path / "x.sr").write_bytes(b"picture")
    assert "this is no sigrok session" in judged("can", tmp_path / "x.sr")[1]
    lines = []
    assert not judge.verdict("can", tmp_path / "none.sr", log=lines.append) and lines[0].startswith("FAIL can")


# ---- the page of the evening ---------------------------------------------------------------------

def test_the_evening_s_wiring_is_the_long_page_s():
    """docs/parts-tests.md is checked against the board's top file. Here its
    header pins are compared with the short page and with the judge."""
    docs = SW.parent / "docs"
    long = dict(re.findall(r"^\| ([^|]+?) \| GPIO\d+(?: in| out)? \| (\d+) \|", (docs / "parts-tests.md").read_text(), re.M))
    page = (docs / "parts-evening.md").read_text()
    for short, name in (("DQ", "DQ"), ("DIN", "Display DIN"), ("CLK", "Display CLK"), ("DC", "DC"), ("CS", "CS"),
                        ("RST", "RST"), ("OUT", "Receiver OUT"), ("Transmit input", "CAN transmit input"),
                        ("Receive output", "CAN receive output"), ("DI", "First module DI"), ("RO", "First module RO"),
                        ("EN", "First module enable")):
        pin = re.search(r"^\| %s(?: \([^|]*\))? \| (\d+)" % short, page, re.M)
        assert pin and pin[1] == long[name], short
    for name, wires in re.findall(r"^    (\w+) +(D0 .*)$", judge.__doc__, re.M):
        for wire, pin in re.findall(r"(D\d)[^,]*?\(header (\d+)\)", wires):
            assert re.search(r"^\| [^|]+ \| %s\b[^|]*\| %s \|" % (pin, wire), page, re.M), (name, wire)
    for name in judge.JUDGES:
        assert re.search(r"Run\s`%s`" % name, page), name
