"""The parts tests of sw/board/parts_tests.py, rehearsed: every script runs
as it is against a model of its part, and against at least one fault it has
to find (a wrong checksum, a wire off, no part at all).

What this shows is the scripts' logic and their programs' timing in the
model. It shows nothing about a real part: none has been connected."""
import re
import shutil
import subprocess
import sys

import pytest

import bench_peers
import sigrok
import util
from mimic import regs as R
from mimic.asm import assemble
from mimic.drivers.hx711 import Hx711
from mimic.drivers.modbus import ModbusDevice
from mimic.host import Host
from parts_desk import (SW, CanAdapter, ClockedLeds, Converter, Desk, Dht, Ds18b20, Keyboard, Knob, LedAndReceiver,
                        LedStick, Pair, Panel, Part, Phy, Scale, TextDisplay, Together, nec_wave)
from sigrok import decode, pack
from test_modbus import crc16

import parts_buses      # noqa: E402  (parts_desk has put sw/board on the path)
import parts_demo       # noqa: E402
import parts_extra      # noqa: E402
import parts_lib        # noqa: E402
import parts_programs   # noqa: E402
import parts_sensors    # noqa: E402
import parts_tests      # noqa: E402

sys.path.insert(0, str(SW / "pc"))
import parts_can        # noqa: E402
import parts_dmx        # noqa: E402
import parts_modbus     # noqa: E402
import parts_setup      # noqa: E402


needs_sigrok = pytest.mark.skipif(not sigrok.HAVE, reason="sigrok-cli is not installed")


@pytest.fixture(scope="session")
def pico_examples(tmp_path_factory):
    """Raspberry Pi's programs, made as the setup script makes them."""
    if not util.OFFICIAL:
        pytest.skip("PIO_EXAMPLES not set")
    place = tmp_path_factory.mktemp("pico")
    (place / "pico_examples.py").write_text(parts_setup.module(util.OFFICIAL))
    sys.path.insert(0, str(place))
    sys.modules.pop("pico_examples", None)
    import pico_examples as module
    yield module
    sys.path.remove(str(place))


# ---- the runner ------------------------------------------------------------------

def test_programs_module_is_current():
    built = {}
    for line in (SW / "board" / "Makefile").read_text().splitlines():
        if line.startswith("PARTS ="):
            for example in line.split("=")[1].split():
                built.update(assemble((SW / "examples" / (example + ".pio")).read_text()))
    names = [n for n in dir(parts_programs) if not n.startswith("_") and n != "Program"]
    assert sorted(names) == sorted(built)
    for name in names:
        assert getattr(parts_programs, name) == built[name], "%s: run make -C sw/board parts_programs.py" % name


def test_no_chip_and_the_wrong_clock_are_named(monkeypatch):
    desk = Desk(monkeypatch)
    inner = desk.sim.bus.read
    desk.sim.bus.read = lambda addr: 0xFFFFFFFF
    assert not desk.run("dht11")
    assert "does not answer" in desk.said[0]
    desk.sim.bus.read = inner
    desk.lines.clear()
    monkeypatch.setattr(desk, "clk_hz", 2000000)        # the script believes in twice the clock ...
    monkeypatch.setattr(parts_lib, "now_us", lambda: desk.model.cycle)         # ... the Pico's time says once
    assert not desk.run("dht11")
    assert desk.said[0].endswith("1.0 MHz") and "needs 2.0 MHz" in desk.said[1]
    assert not parts_tests.run("dht22", log=desk.lines.append)
    assert desk.lines[-1].startswith("choose one of")


@pytest.mark.parametrize("name", parts_tests.TESTS)
def test_the_files_a_test_asks_for_are_there(name):
    module, function, seconds, _ = parts_tests.TESTS[name]
    files = parts_tests.files(name)
    assert len(set(files)) == len(files) and 0 < seconds <= 130
    for f in files:
        if f != "pico_examples.py":
            assert (SW / ("" if "/" in f else "board") / f).exists(), f
    assert "def %s(host, log, clk_hz" % function in (SW / "board" / (module + ".py")).read_text()


@pytest.mark.parametrize("stuck", [0, 0xFFFFFFFF])
@pytest.mark.parametrize("name", parts_tests.TESTS)
def test_nothing_hangs_when_the_chip_stops_answering(monkeypatch, pico_examples, name, stuck):
    """The link breaks just after the first checks: every register reads as
    zeros, or as ones, for ever. Each test must end by itself, not much later
    than its limit, and say FAIL."""
    now = [0]

    class Broken:
        ids = 3

        def read(self, addr):
            now[0] += 150
            self.ids -= addr == R.ID
            return R.ID_VALUE if addr == R.ID and self.ids >= 0 else stuck

        def write(self, addr, data):
            now[0] += 150

    def sleep_ms(ms):
        now[0] += int(1000 * ms) + 10
    monkeypatch.setattr(parts_lib, "now_us", lambda: now[0])
    monkeypatch.setattr(parts_lib, "now_ms", lambda: now[0] // 1000)
    monkeypatch.setattr(parts_lib, "sleep_ms", sleep_ms)
    monkeypatch.setattr(parts_lib, "clock_hz", lambda host, ms: 48000000)
    options = {"ds18b20": dict(second=lambda rom: None, search=lambda: True),
               "sound": dict(adc=lambda count, period: [0] * count)}.get(name, {})
    lines = []
    assert not parts_tests.run(name, host=Host(Broken()), log=lines.append, **options)
    assert lines[-1] == name + ": FAIL"
    assert now[0] < 1000000 * (parts_tests.TESTS[name][2] + 5), "%s took %d s" % (name, now[0] // 1000000)


def test_the_setup_script_copies_what_a_test_needs(tmp_path):
    calls = []

    def run(command, **how):
        calls.append(command[3:])
        return 1 if command[3] == "mkdir" else 0        # the directories are there already
    if util.OFFICIAL:
        out = tmp_path / "pico_examples.py"
        assert parts_setup.main([util.OFFICIAL, "encoder", "--out", str(out)], run=run) == 0
        text = out.read_text()
        assert text.count("SPDX-License-Identifier: BSD-3-Clause") == len(parts_setup.WANTED)
        assert "Redistribution and use" in text
    else:
        assert parts_setup.copy(parts_setup.wanted_files(["encoder"]), run)
    copied = {c for call in calls if call[0] == "cp" for c in call[1:-1]}
    assert copied == {str(SW / ("" if "/" in f else "board") / f) for f in parts_tests.files("encoder")}
    assert [call[-1] for call in calls] == [":mimic", ":mimic/drivers", ":", ":mimic/", ":mimic/drivers/"]
    assert not parts_setup.copy(["witness.py"], lambda command, **how: 1)


ON_THE_PICO = """
import sys
sys.path[:] = [sys.argv[1], ".frozen"]
import parts_tests, parts_lib
from mimic import regs as R
from mimic.host import Host
now = [0]
class Broken:
    ids = 3
    def read(self, addr):
        now[0] += 150000
        self.ids -= addr == R.ID
        return R.ID_VALUE if addr == R.ID and self.ids >= 0 else 0
    def write(self, addr, data):
        now[0] += 150
parts_lib.now_us = lambda: now[0]
parts_lib.now_ms = lambda: now[0] // 1000
parts_lib.since = lambda new, old: new - old
parts_lib.sleep_ms = lambda ms: now.append(now.pop() + int(1000 * ms))
parts_lib.clock_hz = lambda host, ms: 48000000
name = sys.argv[2]
for f in parts_tests.files(name):
    if f != "pico_fpga.py" and not f.endswith("__init__.py"):
        __import__(f[:-3].replace("/", "."))
options = {"sound": {"adc": lambda count, period: [0] * count}}.get(name, {})
parts_tests.run(name, host=Host(Broken()), **options)
"""


@pytest.mark.parametrize("name", parts_tests.TESTS)
def test_the_copied_files_are_all_a_pico_needs(tmp_path, pico_examples, name):
    """MicroPython with nothing on its path but the files that the setup
    script would copy for this one test."""
    if not shutil.which("micropython"):
        pytest.skip("micropython not installed")
    for f in parts_tests.files(name):
        source = pico_examples.__file__ if f == "pico_examples.py" else SW / ("" if "/" in f else "board") / f
        (tmp_path / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(source, tmp_path / f)
    (tmp_path / "main.py").write_text(ON_THE_PICO)
    run = subprocess.run(["micropython", "main.py", str(tmp_path), name], cwd=tmp_path, capture_output=True, text=True,
                         timeout=60)
    assert run.returncode == 0 and "ImportError" not in run.stdout and "NameError" not in run.stdout, run.stdout + run.stderr
    assert run.stdout.endswith("%s: FAIL\n" % name)


def test_the_wiring_tables_are_the_board_s(pico_examples):
    """docs/parts-tests.md against the top file of the FPGA design, the
    header's numbering in the board page, and the pads in the scripts."""
    import parts_infrared
    import parts_light
    board = SW.parent / "flow" / "fpga" / "de10_standard"
    top = (board / "de10_mimic.v").read_text()
    pins = {}                                           # (pad, direction) -> number of the GPIO signal
    first = int(re.search(r"assign GPIO\[(\d+) \+ k\] = uio_oe", top).group(1))
    for k in range(8):
        pins[k, ""] = first + k
    for signal, bit in re.findall(r"assign GPIO\[(\d+)\]\s*= uo_out\[(\d)\]", top):
        pins[8 + int(bit), " out"] = int(signal)
    for k, signal in enumerate(re.search(r"SW\[4:0\] : \{(.*?)\}", top).group(1).split(", ")[::-1]):
        pins[11 + k, " in"] = int(re.search(r"\d+", signal).group())
    page = " ".join((board / "README.md").read_text().split())
    assert "pins 1 to 10 are `GPIO[0]` to `GPIO[9]`" in page and "pins 13 to 28 are `GPIO[10]` to `GPIO[25]`" in page
    assert "pins 31 to 40 are `GPIO[26]` to `GPIO[35]`" in page

    def header(signal):
        return signal + (1 if signal < 10 else 3 if signal < 26 else 5)
    text = (SW.parent / "docs" / "parts-tests.md").read_text()
    rows = re.findall(r"^\|(.*?)\| GPIO(\d+)( in| out)? \| (\d+) \|", text, re.M)
    for name, pad, way, pin in rows:
        assert header(pins[int(pad), way]) == int(pin), (name, pad, way, pin)
    have = {re.sub(r"[`*]", "", name).strip().replace(", 5 V", ""): int(pad) for name, pad, _, _ in rows}
    light, sensors, extra = parts_light, parts_sensors, parts_extra
    assert have == {
        "Display DIN": light.SDA, "Display CLK": light.SCL, "DC": light.DC, "CS": light.CS, "RST": light.RST,
        "DIN": light.LEDS, "DOUT": light.LEDS_BACK, "DATA": sensors.DHT, "DQ": sensors.DQ,
        "Receiver OUT": parts_infrared.RECEIVER, "Sender input": parts_infrared.LED,
        "DT": sensors.HX_DATA, "SCK": sensors.HX_CLOCK, "CLK": sensors.ENCODER + 1,
        "CAN transmit input": parts_buses.CAN_TXD, "CAN receive output": parts_buses.CAN_RXD,
        "First module DI": parts_buses.DI, "First module RO": parts_buses.RO, "First module enable": parts_buses.DE,
        "Second module RO, only for rs485": parts_buses.RO2,
        "sound, PCM5102 | BCK": extra.I2S_BCK, "sound | LCK": extra.I2S_LRCK, "sound | DIN": extra.I2S_DIN,
        "phy, LAN8720 | MDC": extra.MDC, "phy | MDIO": extra.MDIO,
        "text, HD44780 | DB4": 0, "text | DB5": 1, "text | DB6": 2, "text | DB7": 3, "text | RS": 4, "text | R/W": 5,
        "text | E": 6, "apa102, APA102 | DI": extra.APA_DATA, "apa102 | CI": extra.APA_CLOCK,
        "apa102 | DO": extra.APA_BACK, "apa102 | CO": extra.APA_BACK + 1,
        "keyboard, PS/2 | data": extra.PS2_DATA, "keyboard | clock": extra.PS2_DATA + 1}
    assert ("DT ", "13", " in", "25") in [(n[1:], *r) for n, *r in rows]      # (the knob's DT, as well as the scale's)
    for name in parts_tests.TESTS:
        assert "`%s`" % name in text, name


# ---- the display -----------------------------------------------------------------

DISPLAY = dict(sda=7, scl=12, dc=13, cs=14, rst=15)
BARS = [0xFFFF, 0xFFE0, 0x07FF, 0x07E0, 0xF81F, 0xF800, 0x001F, 0x0000]


def test_display(monkeypatch, pico_examples, tmp_path):
    panel = Panel(**DISPLAY)
    desk = Desk(monkeypatch, panel, 1000000, longest_ms=1)
    assert desk.run("display", size=(16, 6), scl_hz=500000), desk.said
    desk.again("display", tmp_path, size=(16, 6), scl_hz=500000)
    assert panel.on and panel.awake and panel.colmod == 0x55 and panel.madctl == 0
    assert panel.picture == {(x, y): BARS[x // 2] for x in range(16) for y in range(6)}
    assert "display identity: 858552 858552 858552, an ST7789 as in the data sheet: correct" in desk.said


@pytest.mark.parametrize("fault,says", [
    (dict(deaf=True), "ffffff ffffff ffffff: WRONG"),   # not there, or the wrong SPI mode
    (dict(one_way=True), "wrote 54, read ff: WRONG"),   # a module whose data wire goes one way only
    (dict(identity=0), "000000 000000 000000: WRONG"),
])
def test_display_that_does_not_answer(monkeypatch, pico_examples, fault, says):
    desk = Desk(monkeypatch, Panel(**DISPLAY, **fault), 1000000, longest_ms=1)
    assert not desk.run("display", size=(8, 2), scl_hz=500000)
    assert any(line.endswith(says) for line in desk.said), desk.said
    assert any("picture only" in line for line in desk.said)


# ---- the LED stick ----------------------------------------------------------------

@pytest.mark.parametrize("leds", [8, 10, 16, 60])
def test_strip(monkeypatch, pico_examples, leds, tmp_path):
    stick = LedStick(8, 11, leds)
    desk = Desk(monkeypatch, stick, 16000000, spi=True, longest_ms=2.5)
    assert desk.run("strip", leds=leds, look_ms=0), desk.said
    desk.again("strip", tmp_path, leds=leds, look_ms=0)
    assert stick.frames == 6 and stick.shown == [0x140000] * leds
    assert stick.widths == {0.375, 0.75}


def test_strip_with_another_number_of_leds_or_no_wire_back(monkeypatch, pico_examples):
    for leds, back in ((7, 11), (9, 11), (8, 10)):
        desk = Desk(monkeypatch, LedStick(8, back, leds), 16000000, longest_ms=1)
        assert not desk.run("strip", look_ms=0), (leds, back)


# ---- DHT11 -------------------------------------------------------------------------

def dht_frame(humidity, degrees, wrong=0):
    data = bytes([humidity, 0, degrees, 5])
    return data + bytes([(sum(data) + wrong) & 255])


def test_dht11(monkeypatch, tmp_path):
    sensor = Dht(1, [dht_frame(40, 20)] + [dht_frame(44, 22)] * 5)
    desk = Desk(monkeypatch, sensor, longest_ms=1)
    assert desk.run("dht11"), desk.said
    desk.again("dht11", tmp_path)
    assert sensor.asked == 6
    assert "DHT11 reading 5: 44.0 % humidity, 22.5 C, checksum right: correct" in desk.said


@pytest.mark.parametrize("replies,says", [
    ([dht_frame(44, 22)] * 3 + [dht_frame(44, 22, wrong=1)] + [dht_frame(44, 22)] * 2, "bad DHT11 checksum: WRONG"),
    ([], "incomplete DHT11 reply: WRONG"),                                  # no sensor on the wire
    ([bytes(5)] * 6, "no room is like that: WRONG"),                        # zeros have a right checksum
    ([dht_frame(44, 20), *[dht_frame(44, 20)] * 4, dht_frame(44, 29)], "but they jump"),
])
def test_dht11_faults(monkeypatch, replies, says):
    desk = Desk(monkeypatch, Dht(1, replies), longest_ms=1)
    assert not desk.run("dht11")
    assert any(line.endswith(says) for line in desk.said), desk.said


# ---- DS18B20 -------------------------------------------------------------------------

def sensor_and_pico(monkeypatch, second=23.0625, **sensor):
    part = Ds18b20(0, bench_peers.SENSOR, **sensor)
    desk = Desk(monkeypatch, part, longest_ms=2)

    def hold(low, ticks):
        part.pull = low
        desk.sim.run(ticks)
        return part.pads()

    def search():
        part.away = True                            # from here the peer plays the Pico and the sensor
        return parts_demo.search(desk.host, desk.log, bench_peers.OneWire(hold, 1), 1000000)
    return desk, dict(second=lambda rom: second if bytes(rom) == part.rom else None, search=search)


def test_ds18b20(monkeypatch, pico_examples, tmp_path):
    desk, wires = sensor_and_pico(monkeypatch)
    assert desk.run("ds18b20", **wires), desk.said
    assert "DS18B20 serial number 28 ef be ad de 00 00 27: correct" in desk.said
    assert any(line.endswith("23.06 C: correct") for line in desk.said)
    assert "the Pico reads 23.0625 C from the same sensor: correct" in desk.said
    desk, wires = sensor_and_pico(monkeypatch)
    assert desk.run("ds18b20", second=wires["second"], search=lambda: True)
    desk.again("ds18b20", tmp_path, second=23.0625)


@pytest.mark.parametrize("fault,says", [
    (dict(damage=4), "WRONG"),                      # one bit of the temperature turned round
    (dict(convert_us=10**9), "85.00 C: WRONG"),     # what it says before the first conversion
    (dict(second=24.0), "the Pico reads 24.0 C from the same sensor: WRONG"),
])
def test_ds18b20_faults(monkeypatch, pico_examples, fault, says):
    desk, wires = sensor_and_pico(monkeypatch, **fault)
    assert not desk.run("ds18b20", **wires)
    assert any(line.endswith(says) for line in desk.said), desk.said


def test_no_ds18b20(monkeypatch, pico_examples):
    desk, wires = sensor_and_pico(monkeypatch)
    desk.part.away = True
    assert not desk.run("ds18b20", **wires)
    assert "nobody answers the reset" in desk.said[-2]


# ---- infrared ---------------------------------------------------------------------------

IR_CLK = 305776                                     # twice the tick of the carrier program


def test_infrared_through_the_air(monkeypatch, pico_examples, tmp_path):
    desk = Desk(monkeypatch, LedAndReceiver(9, 12), IR_CLK, longest_ms=90)
    assert desk.run("infrared", frames=((0x00, 0xFF), (0xA5, 0x3C))), desk.said
    desk.again("infrared", tmp_path, frames=((0x00, 0xFF), (0xA5, 0x3C)))
    assert "infrared: sent c33c5aa5, the receiver gave c33c5aa5: correct" in desk.said


def test_infrared_with_something_in_the_way(monkeypatch, pico_examples):
    desk = Desk(monkeypatch, LedAndReceiver(9, 12, path=False), IR_CLK, longest_ms=90)
    assert not desk.run("infrared", frames=((0x00, 0xFF),))
    assert any(line.endswith("the receiver gave nothing: WRONG") for line in desk.said)


def remote(monkeypatch, frames, seconds=2, **options):
    part = LedAndReceiver(9, 12, wave=nec_wave(frames, IR_CLK))
    desk = Desk(monkeypatch, part, IR_CLK, pause_us=150)
    desk.person = lambda line: setattr(part, "playing", part.playing or line.startswith("Press"))
    return desk.run("remote", seconds=seconds, **options), desk


def key(command, wrong=0):
    return 0xFF00 | command << 16 | (command ^ 255 ^ wrong) << 24


def test_remote(monkeypatch, pico_examples, tmp_path):
    """Three keys, each followed by a repeat code, one of them twice."""
    ok, desk = remote(monkeypatch, [key(0x45), key(0x45), key(0x46), key(0x47)], keys=3)
    assert ok, desk.said
    desk.again("remote", tmp_path, keys=3, seconds=2)


def test_remote_with_damaged_frames_or_none(monkeypatch, pico_examples):
    assert not remote(monkeypatch, [key(0x45, 1), key(0x46, 2), key(0x47), key(0x48)], keys=2)[0]
    assert not remote(monkeypatch, [], keys=2, seconds=0.2)[0]


# ---- the knob -----------------------------------------------------------------------------

ROUND = list(range(1, 81)) + list(range(79, -1, -1))


def turned(monkeypatch, path, **options):
    knob = Knob(13, 14, path)
    desk = Desk(monkeypatch, knob, longest_ms=0.5)

    def person(line):
        knob.turning |= line.startswith("Mark the knob")
    desk.person = person
    return desk.run("encoder", seconds=3, **options), desk


def test_encoder(monkeypatch, pico_examples, tmp_path):
    ok, desk = turned(monkeypatch, ROUND)
    assert ok, desk.said
    desk.again("encoder", tmp_path, seconds=3)
    assert "encoder: highest 80, lowest 0, last 0; expected 80, 0 and 0 (within 8, 8 and 4): correct" in desk.said


@pytest.mark.parametrize("path,says", [
    ([-p for p in ROUND], "It counts the other way round"),
    (ROUND[:120], "highest 80, lowest 0, last 40"),             # not turned back
    ([0], "highest 0, lowest 0, last 0"),                       # nobody turns, or no knob
])
def test_encoder_faults(monkeypatch, pico_examples, path, says):
    ok, desk = turned(monkeypatch, path)
    assert not ok and any(says in line for line in desk.said), desk.said


# ---- the scale ----------------------------------------------------------------------------

def weighed(monkeypatch, loads, noise=40, **options):
    """loads: counts of the empty cell, after each of the three requests."""
    state = {"load": 8000, "n": 0}
    steps = iter(loads)

    def weigh():
        state["n"] += 1
        return state["load"] + (state["n"] * 7919 % (2 * noise + 1) - noise if noise else 0)

    def person(line):
        if line.startswith(("Put", "Take")):
            state["load"] = 8000 + next(steps)
    desk = Desk(monkeypatch, Scale(15, 6, weigh), 4000000, longest_ms=0.1)
    desk.person = person
    return desk.run("hx711", step_s=0.04, **options), desk


def test_hx711(monkeypatch, tmp_path):
    ok, desk = weighed(monkeypatch, [-50000, -100900, -300], grams=500)
    assert ok, desk.said
    desk.again("hx711", tmp_path, step_s=0.04, grams=500)
    assert any("second step / first step = 1.01" in line for line in desk.said)
    assert desk.said[-2].startswith("HX711: -100.")


@pytest.mark.parametrize("loads,noise,says", [
    ([50000, 130000, 0], 40, "second step / first step = 1.6"),     # not two equal weights, or a cell that is not linear
    ([50000, 100000, 9000], 40, "up to 5): WRONG"),                 # it does not come back
    ([0, 0, 0], 40, "no steady change in time"),                    # nothing arrives at the cell
    ([0, 0, 0], 0, "check the four wires"),                         # a stuck converter
])
def test_hx711_faults(monkeypatch, loads, noise, says):
    ok, desk = weighed(monkeypatch, loads, noise)
    assert not ok and any(says in line for line in desk.said), desk.said


def test_no_hx711(monkeypatch):
    class Nothing(Part):
        def pads(self):
            return 1 << 15
    monkeypatch.setattr(parts_sensors, "Hx711", lambda *a: Hx711(*a, watchdog_log2=10))     # (524 ms are long on the model)
    desk = Desk(monkeypatch, Nothing(), 4000000)
    assert not desk.run("hx711")
    assert "HX711 did not become ready" in desk.said[-2]


# ---- CAN --------------------------------------------------------------------------------------

def can_desk(monkeypatch, reply=parts_can.answer, **adapter):
    return Desk(monkeypatch, CanAdapter(4, 5, 24, reply, **adapter), 2400000, pause_us=150, longest_ms=1)


def test_can(monkeypatch, tmp_path):
    desk = can_desk(monkeypatch)
    assert desk.run("can", bitrate=100000, frames=6), desk.said
    desk.again("can", tmp_path, bitrate=100000, frames=6)
    assert [f[0] for f in desk.part.node.heard] == list(range(0x100, 0x106)) and not desk.part.node.errors


@pytest.mark.parametrize("fault,says", [
    (dict(there=False), "nobody acknowledged it"),                          # no adapter on the bus
    (dict(reply=lambda i, d: (i + 0x100, d)), "acknowledged, but the answer was 200 00 00"),
    (dict(reply=lambda i, d: None), "acknowledged, but the answer was missing"),    # the laptop's program is not running
])
def test_can_faults(monkeypatch, fault, says):
    desk = can_desk(monkeypatch, **fault)
    assert not desk.run("can", bitrate=100000, frames=2, wait_ms=6)
    assert any(says in line for line in desk.said), desk.said


def test_the_laptop_s_can_program():
    inbox, sent = [(0x105, b"\x01\x02"), None, (0x7FF, b""), (0x100, b"")], []
    left = iter(range(4))
    assert parts_can.serve(lambda: inbox[next(left)], lambda *f: sent.append(f), log=lambda *a: None,
                           running=lambda: len(sent) < 2) == 2
    assert sent == [(0x205, b"\xfe\xfd"), (0x200, b"")]


# ---- Modbus --------------------------------------------------------------------------------------

def request(*body):
    return bytes(body) + crc16(bytes(body))


class Master:
    """The laptop: sends each request when the answer to the one before has
    arrived whole, and knows what each answer has to be."""

    def __init__(self, exchanges):
        self.exchanges, self.got, self.right = list(exchanges), b"", 0

    def hear(self, byte):
        self.got += bytes([byte])
        if self.got == self.exchanges[0][1]:
            self.right += 1
            self.got = b""
            self.exchanges.pop(0)
            return self.exchanges[0][0] if self.exchanges else None


def modbus_run(monkeypatch, verdict=0x600D, damage=0, **options):
    fixed = (request(0x11, 3, 0, 0, 0, 4), request(0x11, 3, 8, 0x12, 0x34, 0xAB, 0xCD, 0, 0, 0xFF, 0xFF))
    write = request(0x11, 6, 0, 4, 0xBE, 0xEF)
    last = request(0x11, 6, 0, 15, verdict >> 8, verdict & 255)
    master = Master([fixed, (write, write), (request(0x11, 3, 0, 4, 0, 1), request(0x11, 3, 2, 0xBE, 0xEF)), (last, last)])
    pair = Pair(2, 3, 10, 9600, master.hear)
    desk = Desk(monkeypatch, pair, 9600 * 32, pause_us=150)

    def person(line):
        if line.startswith("Modbus: device"):
            first = bytearray(fixed[0])
            first[-1] ^= damage
            pair.send(first, 32)
    desk.person = person
    return desk.run("modbus", least=4, seconds=0.35, **options), desk, master


def test_modbus(monkeypatch, tmp_path):
    ok, desk, master = modbus_run(monkeypatch)
    assert ok, desk.said
    desk.again("modbus", tmp_path, least=4, seconds=0.35)
    assert master.right == 4 and desk.part.collisions == 0
    assert "Modbus: 4 requests answered (at least 4), the laptop says all right: correct" in desk.said


def test_modbus_faults(monkeypatch):
    ok, desk, _ = modbus_run(monkeypatch, verdict=0x0BAD)
    assert not ok and any("the laptop says something was wrong" in line for line in desk.said)
    ok, desk, master = modbus_run(monkeypatch, damage=1)        # a wrong CRC gets silence, and the laptop gives up
    assert not ok and master.right == 0 and "Modbus: 0 requests answered (at least 4), the laptop says nothing: WRONG" in desk.said


class Registers:
    """minimalmodbus.Instrument's two methods, on Mimic's own answers."""

    def __init__(self, spoil=0):
        self.device = ModbusDevice.__new__(ModbusDevice)
        self.device.address, self.device.registers = 0x11, [0x1234, 0xABCD, 0, 0xFFFF] + [0] * 12
        self.spoil, self.calls = spoil, 0

    def read_registers(self, at, count):
        self.calls += 1
        if self.calls == self.spoil:
            raise OSError("no communication with the instrument (no answer)")
        reply = self.device.answer(bytes([0x11, 3, 0, at, 0, count]))
        return [reply[k] << 8 | reply[k + 1] for k in range(3, len(reply), 2)]

    def write_register(self, at, value, functioncode):
        assert functioncode == 6
        assert self.device.answer(bytes([0x11, 6, 0, at, value >> 8, value & 255])) is not None


def test_the_laptop_s_modbus_program():
    good, bad = Registers(), Registers(spoil=7)
    assert parts_modbus.check(good, log=lambda *a: None) and good.device.registers[15] == parts_buses.GOOD
    assert not parts_modbus.check(bad, log=lambda *a: None) and bad.device.registers[15] == parts_buses.BAD
    assert parts_modbus.FIXED == [0x1234, 0xABCD, 0x0000, 0xFFFF]
    assert (parts_modbus.GOOD, parts_modbus.BAD) == (parts_buses.GOOD, parts_buses.BAD)


# ---- DMX512 -----------------------------------------------------------------------------------------

def test_two_rs485_modules(monkeypatch, tmp_path):
    desk = Desk(monkeypatch, Pair(2, 3, 10, 250000, ro2=1), 2000000, pause_us=150)
    assert desk.run("rs485", frames=3), desk.said
    desk.again("rs485", tmp_path, frames=3)
    desk = Desk(monkeypatch, Pair(2, 3, 10, 250000, ro2=1, broken=True), 2000000, pause_us=150)
    assert not desk.run("rs485", frames=2)
    assert "RS-485 frame 0: the second module gave nothing" in desk.said


class Lamp:
    """The laptop: parts_dmx.py's own functions behind a serial port."""

    def __init__(self, spoil=0):
        self.data, self.count, self.spoil = b"", 0, spoil

    def hear(self, byte):
        frame, self.data = parts_dmx.find(self.data + bytes([byte]))
        if frame:
            self.count += 1
            reply = bytearray(parts_dmx.answer(frame))
            if self.count == self.spoil:
                reply[9] ^= 1
            return [None, *reply]


def test_dmx(monkeypatch, tmp_path):
    lamp = Lamp()
    desk = Desk(monkeypatch, Pair(2, 3, 10, 250000, lamp.hear, stop_bits=2, think_us=5000), 2000000, pause_us=150)
    assert desk.run("dmx", frames=4), desk.said
    desk.again("dmx", tmp_path, frames=4)
    assert lamp.count == 4 and desk.part.collisions == 0


def test_dmx_faults(monkeypatch):
    lamp = Lamp(spoil=2)
    desk = Desk(monkeypatch, Pair(2, 3, 10, 250000, lamp.hear, stop_bits=2, think_us=5000), 2000000)
    assert not desk.run("dmx", frames=4)
    assert "DMX512: 1 of 4 frames answered in a row: WRONG" in desk.said
    desk = Desk(monkeypatch, Pair(2, 3, 10, 250000), 2000000)
    assert not desk.run("dmx", frames=4, seconds=0.03, wait_ms=5)
    assert "DMX512: 0 of 4 frames answered in a row: WRONG" in desk.said


def test_the_laptop_s_dmx_program():
    levels = bytes(parts_buses.levels(7))
    noise = b"\x33\x00\xa5\x5a\x01"
    assert parts_dmx.find(noise + b"\x00\x00" + levels + b"\x00") == (levels, b"\x00")
    assert parts_dmx.find(b"\x00" + levels[:-1] + bytes([levels[-1] ^ 1]))[0] is None
    assert parts_dmx.find(b"\x00" + levels[:9]) == (None, b"\x00" + levels[:9])

    class Port:
        in_waiting, inbox, sent, breaks = 0, [b"\x00\x00" + levels[:10], levels[10:]], b"", []

        def read(self, n):
            return self.inbox.pop(0)

        def write(self, data):
            self.sent += data

        def flush(self):
            pass

        def __setattr__(self, name, value):
            if name == "break_condition":
                self.breaks.append(value)
            else:
                self.__dict__[name] = value
    port = Port()
    assert parts_dmx.serve(port, log=lambda *a: None, running=lambda: port.inbox, sleep=lambda s: None) == 1
    assert port.sent == b"\x00" + bytes(v ^ 255 for v in levels) and port.breaks == [True, False]


# ---- if time is left: sound, network chip, text display, APA102, keyboard ------------------------------

def test_sound(monkeypatch, tmp_path):
    dac = Converter(12, 13, 14)
    desk = Desk(monkeypatch, dac, 1536000, longest_ms=55)
    readings, adc = [], dac.adc(8000)

    def keep(*how):
        readings.append(adc(*how))
        return readings[-1]
    assert desk.run("sound", rate=8000, adc=keep), desk.said
    desk.again("sound", tmp_path, rate=8000, adc=readings)
    assert dac.left[10:900] == dac.right[10:900]            # both channels say the same
    dead = Converter(12, 13, 14, dead=True)
    desk = Desk(monkeypatch, dead, 1536000, longest_ms=1)
    assert not desk.run("sound", rate=8000, adc=dead.adc(8000))


@needs_sigrok
def test_the_tone_is_i2s_to_sigrok(monkeypatch):
    """sigrok's decoder, which nobody here wrote, reads the samples."""
    wires = []

    class Probe(Converter):
        def pads(self):
            wires.append(tuple((self.chip.pads_out >> p) & 1 for p in (12, 13, 14)))
            return Converter.pads(self)
    desk = Desk(monkeypatch, Probe(12, 13, 14), 1536000)
    samples = [(997 * k) & 0xFFFF for k in range(1024)]
    parts_extra.tone(desk.host, 0, samples, 1536000, 8000)
    del wires[:]
    desk.sim.run(6 * 32 * 30)
    out = decode(pack(*zip(*wires)), 1536000, "i2s:sck=0:ws=1:sd=2", channels=3)
    left, right = ([int(line.split()[-1], 16) for line in out if line.startswith(side)][3:] for side in ("Left", "Right"))
    first = samples.index(left[0])
    assert len(left) >= 20 and left[:20] == right[:20] == [samples[first - k] for k in range(20)], out[:12]


def test_phy(monkeypatch, tmp_path):
    chip = Phy(12, 3)
    desk = Desk(monkeypatch, chip, 8000000)
    assert desk.run("phy", rounds=8), desk.said
    desk.again("phy", tmp_path, rounds=8)
    assert "MDIO: address 1 is 0007 c0f1" in desk.said and chip.registers[4] == 0x01E1


@pytest.mark.parametrize("fault,says", [
    (dict(address=99), "MDIO: nobody answers"),
    (dict(identity=(0x0022, 0x1560)), "LAN8720 identity 0007 c0fx: WRONG"),
    (dict(stuck=0x0100), "values came back wrong: WRONG"),
])
def test_phy_faults(monkeypatch, fault, says):
    desk = Desk(monkeypatch, Phy(12, 3, **fault), 8000000)
    assert not desk.run("phy", rounds=4)
    assert any(says in line for line in desk.said), desk.said


def test_text_display(monkeypatch, tmp_path):
    glass = TextDisplay()
    desk = Desk(monkeypatch, glass, 1000000)
    assert desk.run("text"), desk.said
    desk.again("text", tmp_path)
    assert glass.on and "".join(chr(glass.memory[k]) for k in range(5)) == "Mimic"
    desk = Desk(monkeypatch, TextDisplay(one_way=True), 1000000)        # R/W tied low, or no display
    assert not desk.run("text", lines=("Mimic",))
    assert any("read '\\x00\\x00\\x00\\x00\\x00': WRONG" in line for line in desk.said)


@pytest.mark.parametrize("leds", [8, 5])
def test_apa102(monkeypatch, pico_examples, leds, tmp_path):
    strip = ClockedLeds(8, 9, 13, leds)
    desk = Desk(monkeypatch, strip, 1000000)
    assert desk.run("apa102", leds=leds), desk.said
    desk.again("apa102", tmp_path, leds=leds)
    assert len(strip.shown) == leds and strip.shown[:3] == [0xE1200000, 0xE1002000, 0xE1000020]


def test_apa102_of_another_length_or_with_no_wire_back(monkeypatch, pico_examples):
    for leds, back in ((7, 13), (9, 13), (8, 0)):
        desk = Desk(monkeypatch, ClockedLeds(8, 9, back, leds), 1000000)
        assert not desk.run("apa102"), (leds, back)


def typed(monkeypatch, codes, **options):
    keys = Keyboard(2, codes, **options)
    desk = Desk(monkeypatch, keys, 1000000, pause_us=150, longest_ms=1)
    desk.person = lambda line: setattr(keys, "typing", keys.typing or line.startswith("Type"))
    return desk.run("keyboard", seconds=0.05), desk


def test_keyboard(monkeypatch, tmp_path):
    word = [byte for code in (0x3A, 0x43, 0x3A, 0x43, 0x21) for byte in (code, 0xF0, code)]
    ok, desk = typed(monkeypatch, [0xAA] + word)
    assert ok, desk.said
    desk.again("keyboard", tmp_path, seconds=0.05)
    ok, desk = typed(monkeypatch, word, damage=3)               # one parity bit wrong
    assert not ok and any("1 bytes with wrong parity: WRONG" in line for line in desk.said), desk.said
    assert not typed(monkeypatch, [])[0]


# ---- at the board's clock ---------------------------------------------------------------------------------

BOARD = 48000000                                    # the tests above run at a lower one, because the model is slow


def test_display_at_48_mhz(monkeypatch, pico_examples):
    panel = Panel(**DISPLAY)
    desk = Desk(monkeypatch, panel, BOARD, longest_ms=0.01)
    assert desk.run("display", size=(8, 4)), desk.said
    assert panel.picture == {(x, y): BARS[x] for x in range(8) for y in range(4)}


def test_strip_at_48_mhz(monkeypatch, pico_examples):
    stick = LedStick(8, 11, 8)
    desk = Desk(monkeypatch, stick, BOARD, longest_ms=0.6)
    assert desk.run("strip", look_ms=0), desk.said
    assert stick.widths == {0.375, 0.75}            # microseconds


def test_can_at_48_mhz(monkeypatch):
    """125 kbit/s, and a transceiver that takes 230 ns there and back."""
    desk = Desk(monkeypatch, CanAdapter(4, 5, BOARD // 125000, parts_can.answer, wait_bits=100, delay=11), BOARD,
                pause_us=15, longest_ms=1)
    assert desk.run("can", frames=1), desk.said


def test_dmx_at_48_mhz(monkeypatch):
    desk = Desk(monkeypatch, Pair(2, 3, 10, 250000, Lamp().hear, stop_bits=2, think_us=4000), BOARD)

    def person(line):
        desk.pause = 150 * 48 if line.startswith("DMX512: keep") else 0
    desk.person = person
    assert desk.run("dmx", frames=1), desk.said


# ---- three parts at once ---------------------------------------------------------------------------------

def three(monkeypatch, leds=8, moves=40, slow_us=0, one_way=False):
    panel, stick = Panel(**DISPLAY, one_way=one_way), LedStick(8, 11, leds)
    knob = Knob(13, 14, list(range(1, moves + 1)), step_us=200, bounce_us=3)
    desk = Desk(monkeypatch, Together(panel, stick, knob), 8000000, longest_ms=0.5)

    def person(line):
        if line.startswith("Turn the knob"):
            knob.turning, desk.pause = True, slow_us * 8
    desk.person = person
    ok = desk.run("video", size=(16, 32), scl_hz=1000000, leds=8, steps_per_led=2, seconds=0.06, turns=1,
                  frames=6)
    return ok, desk, panel, stick


def test_three_parts_at_once(monkeypatch, pico_examples, tmp_path):
    ok, desk, panel, stick = three(monkeypatch, slow_us=50)
    assert ok, desk.said
    desk.again("video", tmp_path, size=(16, 32), scl_hz=1000000, leds=8, steps_per_led=2, seconds=0.06, turns=1,
               frames=6)
    summary = desk.said[-2]
    sent, right, both = (int(re.search(p, summary).group(1)) for p in (
        r"(\d+) strip frames", r"(\d+) of \d+ strip", r"(\d+) of them while"))
    assert sent == right >= 6 and both >= 2, summary            # pixels and LED data really were on the wires together
    assert panel.on and len({colour for colour in panel.picture.values()}) == 2


def test_three_parts_with_one_led_missing(monkeypatch, pico_examples):
    ok, desk, _, _ = three(monkeypatch, leds=7)
    assert not ok and "0 of" in desk.said[-2]


def test_the_demo_fits(pico_examples):
    """The numbers in docs/parts-tests.md: words, machines and pads."""
    words = [len(p.instructions) for p in (pico_examples.st7789_lcd, pico_examples.ws2812, parts_programs.strip_return,
                                           pico_examples.quadrature_encoder)]
    assert words == [2, 4, 3, 24] and max(words) <= R.IMEM_WORDS
    page = (SW.parent / "docs" / "parts-tests.md").read_text()
    assert "2, 4, 3 and 24" in page and "33 of the 128" in page and sum(words) == 33


def test_full_panel(monkeypatch, pico_examples):
    panel = Panel(**DISPLAY)
    desk = Desk(monkeypatch, panel, 1000000, longest_ms=1, pause_us=25)
    assert desk.run("display"), desk.said
    assert panel.on and panel.picture == {(x, y): BARS[x // 30] for x in range(240) for y in range(320)}


def test_full_video(monkeypatch, pico_examples):
    panel, strip = Panel(**DISPLAY), LedStick(8, 11, 8)
    knob = Knob(13, 14, list(range(1, 130)), step_us=100, bounce_us=3)
    desk = Desk(monkeypatch, Together(panel, strip, knob), 8000000, longest_ms=1, pause_us=5)

    def person(line):
        if line.startswith("Turn the knob"):
            knob.turning = True

    desk.person = person
    assert desk.run("video"), desk.said
    assert panel.on and strip.frames >= 50
    assert set(panel.picture) == {(x, y) for x in range(240) for y in range(320)}
    assert {panel.picture[x, 319] for x in range(240)} == {0, 0x07FF}


def test_video_without_readback(monkeypatch, pico_examples):
    ok, desk, panel, strip = three(monkeypatch, one_way=True)
    assert not ok and any("picture only" in line for line in desk.said)
    assert panel.on and len(panel.picture) == 16 * 32 and strip.frames >= 6


def test_joined_enable():
    pair = Pair(2, 3, 10, 250000, ro2=1)
    pair.chip = type("Chip", (), dict(pads_oe=4, pads_out=1 << 10))
    assert pair.pads() == 1 << 3  # DI low, local RO pulled high, second RO low
    pair.chip.pads_out = 0
    pair.sending = [0]
    assert pair.pads() == 0       # both hear the adapter
