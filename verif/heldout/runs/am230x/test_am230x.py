"""am230x (the single-wire bus of the Aosong AM2302 / DHT22), held-out round.

The programs of am230x.pio run on the reference model (mimic.sim.Sim) at
the chip's 40 MHz clock; the level of the wire at every clock goes to
sigrok's `am230x` decoder, and what the decoder reports is compared with
what was sent, for three contents drawn from a seed.

    cd sw && python3 -m pytest -q ../verif/heldout/runs/am230x/test_am230x.py

Before that, in the shell (the round's pinned decoders):
    export SIGROKDECODE_DIR=/tmp/sigrok_src/lsd/decoders LD_LIBRARY_PATH=/tmp/sigrok_judge

What is tested:
  - both roles on one chip, on one modelled wire (the content goes from the
    host's SPI side of the sensor machine, over the wire, to the host's
    side of the MCU machine, and the decoder reads the wire);
  - the sensor role alone, with a start made by the test (1, 1.5 and 3 ms);
  - the MCU role alone, against a sensor modelled in the test from the
    data sheet's numbers, at the ends of the ranges it gives;
  - the waveform against the data sheet, to the microsecond;
  - programs made wrong on purpose, which must not be accepted.
"""
import pathlib
import random
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[3]
for p in (ROOT / "sw", ROOT / "sw" / "tests", HERE):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import pytest

import sigrok
from mimic.asm import assemble
from mimic.sim import Sim

import driver
from driver import Am230xHost, Am230xSensor, checksum

pytestmark = pytest.mark.skipif(not sigrok.HAVE, reason="sigrok-cli is not installed")

CLK = 40_000_000                                 # the chip's clock
US = CLK // 1_000_000                            # clocks in a microsecond
SENSOR_PIN, MCU_PIN = 2, 5                       # two bidirectional pads, joined by the wire
SEED = 0xA230
SOURCE = (HERE / "am230x.pio").read_text()
PROGS = assemble(SOURCE)


def contents(seed=SEED, n=3):
    """Three readings: four bytes each (integral RH, decimal RH, integral T,
    decimal T), drawn from the seed."""
    rng = random.Random(seed)
    return [bytes(rng.randrange(256) for _ in range(4)) for _ in range(n)]


# ---- the wire ----------------------------------------------------------------
class Wire:
    """One wire with a pull-up: low while a pad of the chip pulls it low, or
    while `other(clock, level a clock ago)` says something else does. `level`
    is the wire at every clock."""

    def __init__(self, pins, other=None, spi=False):
        self.pins, self.other, self.level = pins, other, []
        self.sim = Sim(pads=self._pads, spi=spi)

    def _pads(self):
        sim = getattr(self, "sim", None)
        low = False
        if sim is not None and sim.oe:
            out, oe = sim.out[-1], sim.oe[-1]
            low = any((oe >> p) & 1 and not (out >> p) & 1 for p in self.pins)
        if self.other is not None and self.other(len(self.level), self.level[-1] if self.level else 1):
            low = True
        self.level.append(0 if low else 1)
        return 0 if low else sum(1 << p for p in self.pins)

    def run_us(self, us):
        self.sim.run(int(us * US))

    def pulses(self):
        """The wire as (level, microseconds) runs, without the first and the last."""
        out = []
        for v in self.level:
            if out and out[-1][0] == v:
                out[-1][1] += 1
            else:
                out.append([v, 1])
        return [(v, n / US) for v, n in out[1:-1]]


class Starts:
    """Something that pulls the wire low for a given time when told to: the
    MCU's start, made by the test."""

    def __init__(self):
        self.spans = []

    def __call__(self, clock, level):
        return any(a <= clock < b for a, b in self.spans)

    def start(self, wire, us):
        a = len(wire.level) + 1
        self.spans.append((a, a + int(us * US)))


class ModelSensor:
    """A sensor written from the data sheet, for the chip's MCU role: after
    a low of 1 ms or more it waits `delay` us, answers with 80 us low and
    80 us high and sends the 40 bits (50 us low, then `zero` or `one` us
    high), and ends with a last low of 50 us."""

    def __init__(self, delay=30, zero=27, one=70, bits=40):
        self.delay, self.zero, self.one, self.bits = delay, zero, one, bits
        self.data = None
        self.low_since = None
        self.lows = []                           # (from, to) clocks where the sensor pulls low

    def __call__(self, clock, level):
        if any(a <= clock < b for a, b in self.lows):
            return True
        if self.lows and clock < self.lows[-1][1] + US:
            return False                         # (its own low is not a start)
        if level == 0:
            if self.low_since is None:
                self.low_since = clock
        else:
            if self.low_since is not None and clock - self.low_since >= 1000 * US and self.data is not None:
                self._answer(clock)
            self.low_since = None
        return False

    def _answer(self, clock):
        frame = self.data + bytes([checksum(self.data)])
        bits = [(byte >> (7 - k)) & 1 for byte in frame for k in range(8)][:self.bits]
        t = clock + self.delay * US
        self.lows = [(t, t + 80 * US)]
        t += 160 * US
        for bit in bits:
            self.lows.append((t, t + 50 * US))
            t += (50 + (self.one if bit else self.zero)) * US
        self.lows.append((t, t + 50 * US))
        self.data = None


# ---- the judge ---------------------------------------------------------------
def judge(wire):
    """Everything sigrok's am230x decoder reports for the wire, sampled at
    every clock of the chip."""
    return sigrok.decode(wire.level, CLK, "am230x:sda=0", channels=1)


def values(lines):
    """The decoder's own reading of the bytes as physical values: shown in
    the report, not compared (the data sheet at hand names the bytes and
    does not say how they make a number)."""
    return [x for x in lines if x.startswith(("Humidity", "Temperature"))]


def protocol(lines):
    return [x for x in lines if not x.startswith(("Humidity", "Temperature"))]


def expected(data, check=None):
    """What the decoder should report for one reading, values left out."""
    frame = bytes(data) + bytes([checksum(data) if check is None else check])
    out = ["Start", "Response"]
    for byte in frame:
        out += ["Bit: %d" % ((byte >> (7 - k)) & 1) for k in range(8)]
        out.append("Byte: 0x%02x" % byte)
    return out + ["Checksum: OK", "End"]


# ---- benches -----------------------------------------------------------------
def both_roles(readings, progs=PROGS, spi=False, check=None):
    """The chip as the MCU on one pad and as the sensor on another, the two
    pads on one wire. Returns the wire and what the MCU's driver read.
    `spi`: the drivers reach the chip through its SPI port. `check`: a
    check-sum to send in place of the right one."""
    wire = Wire([SENSOR_PIN, MCU_PIN], spi=spi)
    sensor = Am230xSensor(wire.sim.host, 0, progs["am230x_sensor"], SENSOR_PIN, CLK)
    mcu = Am230xHost(wire.sim.host, 1, progs["am230x_host"], MCU_PIN, CLK)
    wire.run_us(100)
    got = []
    for data in readings:
        assert sensor.set_reading(data, check)
        mcu.request()
        wire.run_us(6400)                        # 1 ms of start, 0.2 of response, at most 4.9 of bits
        got.append(mcu.reading())
        assert sensor.queued() == 0 or got[-1] is None
    return wire, got


def sensor_alone(readings, start_us, progs=PROGS, check=None):
    """The chip as the sensor; the starts are made by the test."""
    mcu = Starts()
    wire = Wire([SENSOR_PIN], mcu)
    sensor = Am230xSensor(wire.sim.host, 0, progs["am230x_sensor"], SENSOR_PIN, CLK)
    wire.run_us(100)
    for data, us in zip(readings, start_us):
        assert sensor.set_reading(data, check)
        mcu.start(wire, us)
        wire.run_us(us + 5400)
    return wire


def mcu_alone(readings, shapes, progs=PROGS):
    """The chip as the MCU; the sensor is the test's model."""
    got, waves = [], []
    for data, shape in zip(readings, shapes):
        sensor = ModelSensor(**shape)
        wire = Wire([MCU_PIN], sensor)
        mcu = Am230xHost(wire.sim.host, 0, progs["am230x_host"], MCU_PIN, CLK)
        wire.run_us(100)
        sensor.data = data
        mcu.request()
        wire.run_us(6500)
        got.append((mcu.reading(), mcu.timed_out()))
        waves.append(wire)
    return waves, got


# ---- the tests ---------------------------------------------------------------
def test_both_roles_on_one_wire(capsys):
    """Three readings from the seed go in at the sensor's side and come out
    at the MCU's side; sigrok reads the wire between them."""
    readings = contents()
    wire, got = both_roles(readings)
    out = judge(wire)
    with capsys.disabled():
        print("\nsent:", [r.hex() for r in readings])
        print("the chip's MCU side read:", [(g[0].hex(), g[1]) if g else None for g in got])
        print("the decoder's values:", values(out))
        print("the decoder's first reading:", out[:out.index("End") + 1])
    assert got == [(r, True) for r in readings]
    assert protocol(out) == [x for r in readings for x in expected(r)]
    assert len(values(out)) == 2 * len(readings)
    # The data sheet names bytes 1 and 3 "integral RH data" and "integral T
    # data". The decoder's `dht11` setting reports exactly those two bytes as
    # the values (its default setting reads each pair of bytes as one number
    # of tenths, which this data sheet does not say).
    plain = values(sigrok.decode(wire.level, CLK, "am230x:sda=0:device=dht11", channels=1))
    assert [int(float(x.split()[1])) for x in plain] == [b for r in readings for b in (r[0], r[2])]


def test_both_roles_through_the_spi_port():
    """The same with the chip's SPI port between the drivers and the chip,
    so that the host's every word takes the time it takes on the wire."""
    readings = contents(SEED + 6, 1)
    wire, got = both_roles(readings, spi=True)
    assert got == [(readings[0], True)]
    assert protocol(judge(wire)) == expected(readings[0])


def test_sensor_role_with_starts_of_the_test():
    """The sensor's program alone: starts of 1 ms (the shortest the data
    sheet allows), 1.5 ms and 3 ms, made by the test."""
    readings = contents(SEED + 1)
    wire = sensor_alone(readings, [1000, 1500, 3000])
    assert protocol(judge(wire)) == [x for r in readings for x in expected(r)]


def test_the_wave_is_the_data_sheets():
    """Every level of an answer has the length the data sheet gives, to the
    microsecond, so the program is right by the specification and not only
    by what a decoder tolerates."""
    data = contents(SEED + 2, 1)[0]
    wire = sensor_alone([data], [1000])
    p = wire.pulses()
    assert p[0] == (0, 1000.0)                                    # the test's start
    assert p[1][0] == 1 and 20 <= p[1][1] <= 40                   # "wait 20-40us for response"
    assert p[2:4] == [(0, 80.0), (1, 80.0)]
    frame = data + bytes([checksum(data)])
    bits = [(byte >> (7 - k)) & 1 for byte in frame for k in range(8)]
    want = [x for bit in bits for x in ((0, 50.0), (1, 70.0 if bit else 27.0))]
    assert p[4:] == want + [(0, 50.0)]                            # ... and the last low, then the wire rests


def test_mcu_role_against_a_modelled_sensor():
    """The MCU's program alone, with a sensor at the ends of the data
    sheet's ranges: response after 20, 30 and 40 us; a 0 of 26, 27 and
    28 us. The decoder reads the same wire, start included."""
    readings = contents(SEED + 3)
    shapes = [dict(delay=20, zero=26), dict(delay=30, zero=27), dict(delay=40, zero=28)]
    waves, got = mcu_alone(readings, shapes)
    assert got == [((r, True), False) for r in readings]
    for wire, r in zip(waves, readings):
        assert protocol(judge(wire)) == expected(r)
        assert wire.pulses()[0] == (0, 1025.0)                    # the start: "at least 1 ms"


def test_mcu_role_without_a_sensor():
    """Nothing answers: no reading, the watchdog flag is up, and the next
    request works."""
    sensor = ModelSensor()
    wire = Wire([MCU_PIN], sensor)
    mcu = Am230xHost(wire.sim.host, 0, PROGS["am230x_host"], MCU_PIN, CLK)
    mcu.request()
    wire.run_us(1600)
    assert mcu.reading() is None and mcu.timed_out()
    data = contents(SEED + 4, 1)[0]
    sensor.data = data
    mcu.request()
    wire.run_us(6500)
    assert mcu.reading() == (data, True) and not mcu.timed_out()


def test_a_wrong_checksum_is_seen_by_both(capsys):
    """The judge is not a rubber stamp: the right program with a check-sum
    that is off by one."""
    data = contents(SEED + 5, 1)[0]
    bad = (checksum(data) + 1) & 0xFF
    wire, got = both_roles([data], check=bad)
    out = protocol(judge(wire))
    assert out != expected(data, bad) and out[:-2] == expected(data, bad)[:-2]
    assert "Checksum: OK" not in out
    assert got == [(data, False)]                # the chip's MCU side: the bytes, and "the check-sum does not fit"
    with capsys.disabled():
        print("\nwith a check-sum off by one the decoder ends:", out[-3:])


def wrong(old, new, program="am230x_sensor"):
    """The programs with one line changed."""
    assert SOURCE.count(old) == 1, old
    progs = assemble(SOURCE.replace(old, new))
    assert progs[program].instructions != PROGS[program].instructions
    return progs


WRONG_SENSORS = {
    "a 1 as short as a 0": ("    nop                 [31]\n    nop                 [11]    ; ... 43 us more",
                            "    nop\n    nop                         ; ... 43 us more"),
    "no response before the bits": ("    set pindirs, 1      [31]    ; response: low for 80 us",
                                    "    set pindirs, 0      [31]    ; response: low for 80 us"),
    "the bit's low never let go": ("    set pindirs, 0      [23]    ; high: 24 us here",
                                   "    set pindirs, 1      [23]    ; high: 24 us here"),
    "the decision reads two bits": ("    out pc, 1 ", "    out pc, 2 "),
    "no last low": ("    set pindirs, 1      [24]    ; the end: low for 50 us once more",
                    "    set pindirs, 0      [24]    ; the end: low for 50 us once more"),
}


@pytest.mark.parametrize("what", sorted(WRONG_SENSORS))
def test_a_wrong_sensor_program_is_not_accepted(what):
    data = contents()[0]
    wire = sensor_alone([data], [1000], progs=wrong(*WRONG_SENSORS[what]))
    assert protocol(judge(wire)) != expected(data)


def test_a_wrong_mcu_program_is_not_accepted():
    """A start of 65 us instead of a millisecond: the chip's own sensor does
    not answer it, the MCU side reads nothing, the decoder reports no
    reading."""
    data = contents()[0]
    progs = wrong("    set y, 31\n", "    set y, 1\n", "am230x_host")
    wire, got = both_roles([data], progs)
    assert got == [None]
    assert protocol(judge(wire)) != expected(data)
    assert not any(x.startswith("Byte") for x in judge(wire))
