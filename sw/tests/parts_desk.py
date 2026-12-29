"""A desk for the parts tests: the chip's model, a clock that the scripts
read in place of the Pico's, and models of the parts, written from their data
sheets (docs/parts-tests.md has the links) and not from the scripts.

A part is an object with `pads()`: called once a clock, it looks at what the
chip drives and returns the levels it puts on the chip's inputs. The models
have no analog side: no resistor, no voltage and no bounce unless a test
adds it.
"""
import json
import pathlib
import shutil
import subprocess
import sys

from mimic.host import Host
from mimic.sim import Sim

SW = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SW / "board"))

import parts_lib        # noqa: E402
import parts_tests      # noqa: E402


class Recorder:
    def __init__(self, bus, events, then):
        self._bus, self._events, self._then = bus, events, then

    def read(self, addr):
        value = self._bus.read(addr)
        self._events.append(["r", addr, value])
        self._then()
        return value

    def write(self, addr, data):
        self._events.append(["w", addr, data])
        self._bus.write(addr, data)
        self._then()

    def __getattr__(self, name):
        # The bus under MicroPython has only read and write. It does not know
        # whether the store was used, so clear() must not know it here either.
        if name in ("_stream_tx", "_stream_rx", "_pages_used"):
            raise AttributeError(name)
        return getattr(self._bus, name)


class Desk:
    """clk_hz: the scripts are told this clock, far below the board's 48 MHz
    where a part allows it, because the model is slow. spi: put the SPI port
    in between, so that each register access takes hundreds of clocks.
    pause_us: or let this much time pass after each access; a Pico at 1 MHz
    needs something like 150.
    longest_ms: of a sleep of more than a millisecond only this much is
    simulated, the rest passes on the script's clock alone."""

    def __init__(self, monkeypatch, part=None, clk_hz=1000000, spi=False, longest_ms=1e9, pause_us=0):
        self.clk_hz, self.longest, self.skipped_us = clk_hz, longest_ms, 0
        self.part, self.lines = part, []
        self.person = None                              # called with every line the script prints
        self.sim = Sim(pads=part.pads if part else None, spi=spi)
        self.sim.model_bus.trace = None
        self.model = self.sim.model
        if part:
            part.chip = self.model
            part.clk_hz = clk_hz
        self.events = []                                # what the script did and saw, for MicroPython to repeat
        self.pause = pause_us * clk_hz // 1000000
        self.host = Host(Recorder(self.sim.bus, self.events, lambda: self.sim.run(self.pause)))
        self.examples = getattr(sys.modules.get("pico_examples"), "__file__", "").rpartition("/")[0] or "/none"
        monkeypatch.setattr(parts_lib, "now_us", self.now_us)
        monkeypatch.setattr(parts_lib, "now_ms", lambda: self.now_us() // 1000)
        monkeypatch.setattr(parts_lib, "sleep_ms", self.sleep_ms)
        monkeypatch.setattr(parts_tests, "CLOCK_MS", 1)
        monkeypatch.chdir(SW / "board")

    def now_us(self):
        now = self.model.cycle * 1000000 // self.clk_hz + self.skipped_us
        self.events.append(["t", now])
        return now

    def sleep_ms(self, ms):
        self.events.append(["s", ms, None])
        now = ms if ms <= 1 else min(ms, self.longest)
        self.sim.run(int(now * self.clk_hz / 1000))
        self.skipped_us += int((ms - now) * 1000)

    def log(self, line):
        self.lines.append(line)
        if self.person is not None:
            self.person(line)

    def run(self, name, **options):
        ok = parts_tests.run(name, host=self.host, log=self.log, clk_hz=self.clk_hz, **options)
        assert self.lines[-1] == "%s: %s" % (name, "PASS" if ok else "FAIL")
        assert self.model.sm_enable == 0, "a machine was left running"
        self.said = [line for line in self.lines if not line.startswith("sha256")]
        return ok

    def again(self, name, tmp_path, **options):
        """The same test once more, by MicroPython, from the recording. It
        has to do and to print the same. (Without MicroPython: nothing.)"""
        if not shutil.which("micropython"):
            return
        record = dict(name=name, events=self.events, clk_hz=self.clk_hz, options=options, clock_ms=1)
        (tmp_path / "record.json").write_text(json.dumps(record))
        run = subprocess.run(["micropython", "-X", "heapsize=256m", str(SW / "tests" / "parts_upy.py"),
                              str(tmp_path / "record.json"), str(SW), self.examples],
                             capture_output=True, text=True, timeout=300)
        assert run.returncode == 0, run.stdout[-2000:] + run.stderr[-2000:]
        assert run.stdout.splitlines()[:-1] == self.said


class Part:
    chip = None
    clk_hz = 1000000

    def out(self, pad):
        """The level the chip drives on a pad, None if it lets go."""
        if pad < 8 and not (self.chip.pads_oe >> pad) & 1:
            return None
        return (self.chip.pads_out >> pad) & 1


class Panel(Part):
    """An ST7789 behind its four-wire serial port: takes SDA and D/C at each
    rising clock edge while selected, and shows the bits of an answer after
    the falling edges. Pixels go into a small picture."""

    def __init__(self, sda, scl, dc, cs, rst, identity=0x858552, deaf=False, one_way=False):
        self.wires = sda, scl, dc, cs, rst
        self.identity, self.deaf, self.one_way = identity, deaf, one_way
        self.was = 0
        self.picture, self.on, self.awake = {}, False, False
        self.low_since = None
        self.reset_state()

    def reset_state(self):
        self.madctl, self.colmod = 0, 0x66
        self.bits, self.count, self.answer, self.level = 0, 0, [], 1
        self.command, self.data = None, []
        self.x, self.y, self.window = 0, 0, [0, 239, 0, 319]
        self.on = self.awake = False
        self.commands = []

    def pads(self):
        sda, scl, dc, cs, rst = self.wires
        o = self.chip.pads_out
        now = (o >> scl) & 1
        if not (o >> rst) & 1:
            if not self.commands and self.answer == []:
                return 1 << sda
            self.reset_state()
            return 1 << sda
        if (o >> cs) & 1 or self.deaf:
            self.bits = self.count = 0
            self.answer = []
            self.was = now
            return 1 << sda
        if now and not self.was:
            if self.answer:
                assert self.out(sda) is None, "both ends drive SDA"
            else:
                self.bits = (self.bits << 1 | ((o >> sda) & 1)) & 0xFF
                self.count += 1
                if self.count == 8:
                    self.count = 0
                    self.byte(self.bits, (o >> dc) & 1)
        elif self.was and not now and self.answer:
            self.level = self.answer.pop(0)
            if not self.answer:
                self.answer = [1]                       # stays an output until it is deselected
        self.was = now
        driving = self.answer and not self.one_way
        return (self.level if driving else 1) << sda

    def byte(self, value, is_data):
        if not is_data:
            self.command, self.data = value, []
            self.commands.append(value)
            reply = {0x04: (self.identity, 25), 0x0B: (self.madctl, 8), 0x0C: (self.colmod, 8)}.get(value)
            if reply:                                   # (25: an empty clock comes before 24 bits)
                self.answer = [(reply[0] >> k) & 1 for k in range(reply[1] - 1, -1, -1)]
                self.level = 1
            self.awake |= value == 0x11
            self.on |= value == 0x29
            if value == 0x2C:
                self.x, self.y = self.window[0], self.window[2]
            return
        self.data.append(value)
        if self.command == 0x36:
            self.madctl = value & 0xFC
        elif self.command == 0x3A:
            self.colmod = value
        elif self.command in (0x2A, 0x2B) and len(self.data) == 4:
            at = 0 if self.command == 0x2A else 2
            self.window[at:at + 2] = [self.data[0] << 8 | self.data[1], self.data[2] << 8 | self.data[3]]
        elif self.command == 0x2C and len(self.data) == 2:
            self.picture[self.x, self.y] = self.data[0] << 8 | self.data[1]
            self.data = []
            self.x += 1
            if self.x > self.window[1]:
                self.x, self.y = self.window[0], self.y + 1
                if self.y > self.window[3]:
                    self.y = self.window[2]


class LedStick(Part):
    """WS2812B: the first LED keeps 24 bits and passes on the rest, each pulse
    made afresh, and so does the next. 50 us of low ends the frame. The
    pulses it takes are checked against the data sheet's limits."""

    def __init__(self, din, back, leds):
        self.din, self.back, self.leds = din, back, leds
        self.shown, self.frames = [], 0
        self.bits, self.t, self.rise, self.was, self.fall = [], 0, 0, 0, 0
        self.coming = []
        self.widths = set()

    def us(self, clocks):
        return clocks * 1e6 / self.clk_hz

    def pads(self):
        self.t += 1
        now = self.out(self.din)
        if now and not self.was:
            self.rise = self.t
        elif self.was and not now:
            width = self.us(self.t - self.rise)
            self.widths.add(round(width, 3))
            assert 0.25 <= width <= 0.55 or 0.7 <= width <= 1.0, "a pulse of %.2f us" % width
            bit = int(width > 0.6)
            if len(self.bits) >= 24 * self.leds:        # not for these LEDs: out again, a microsecond later
                start = self.rise + round(1e-6 * self.clk_hz)
                self.coming.append((start, start + round((0.8e-6 if bit else 0.35e-6) * self.clk_hz)))
            self.bits.append(bit)
            self.fall = self.t
        if not now and self.bits and self.us(self.t - self.fall) > 50:
            words = [int("".join(map(str, self.bits[k:k + 24])), 2) for k in range(0, len(self.bits) - 23, 24)]
            self.shown = words[:self.leds]
            self.frames += 1
            self.bits = []
        self.was = now
        while self.coming and self.t >= self.coming[0][1]:
            self.coming.pop(0)
        return int(bool(self.coming) and self.t >= self.coming[0][0]) << self.back


class Together(Part):
    """Several parts on one chip: each looks after its own pads."""

    def __init__(self, *parts):
        self.__dict__["parts"] = parts

    def __setattr__(self, name, value):
        self.__dict__[name] = value
        for part in self.parts:
            setattr(part, name, value)

    def pads(self):
        levels = 0
        for part in self.parts:
            levels |= part.pads()
        return levels


class OnTheWire(Part):
    """What the parts on one pulled-up wire have in common, at a clock a
    microsecond: is the chip pulling it low, and for how long has it?"""

    def __init__(self, pad):
        self.pad, self.t, self.low_for, self.was_low = pad, 0, 0, False

    def master_low(self):
        assert self.out(self.pad) != 1, "the chip drives the shared wire high"
        return self.out(self.pad) == 0


class Dht(OnTheWire):
    """DHT11: after at least 18 ms of low it answers with the measurement
    before this one. replies: an iterable of five-byte answers, None for
    silence."""

    def __init__(self, pad, replies):
        OnTheWire.__init__(self, pad)
        self.replies, self.wave, self.asked = iter(replies), [], 0

    def pads(self):
        low = self.master_low()
        if low:
            self.low_for += 1
        elif self.low_for:
            assert 18000 <= self.low_for <= 30000, "a start signal of %d us" % self.low_for
            self.low_for, self.asked = 0, self.asked + 1
            reply = next(self.replies, None)
            if reply is not None:
                self.wave = [1] * 13 + [0] * 83 + [1] * 87
                for byte in reply:
                    for k in range(7, -1, -1):
                        self.wave += [0] * 54 + [1] * (71 if (byte >> k) & 1 else 24)
                self.wave += [0] * 54
                self.wave.reverse()
        level = self.wave.pop() if self.wave else 1
        return 0 if low else level << self.pad


def crc8(data):
    """1-Wire's check byte, from its polynomial x^8 + x^5 + x^4 + 1."""
    crc = 0
    for byte in data:
        for k in range(8):
            crc = (crc >> 1) ^ (0x8C if (crc ^ (byte >> k)) & 1 else 0)
    return crc


class Ds18b20(OnTheWire):
    """A DS18B20 with one conversion: reset and presence, read ROM, skip ROM,
    convert, read scratchpad. The scratchpad holds 85 degrees until a
    conversion has run for convert_us. `pull`: pads that somebody else on the
    wires holds low. `away`: this sensor is not there."""

    def __init__(self, pad, rom, raw=0x0171, convert_us=1000, damage=0):
        OnTheWire.__init__(self, pad)
        self.rom, self.raw, self.convert_us, self.damage = rom, raw, convert_us, damage
        self.pull, self.away = 0, False
        self.hold_from = self.hold_until = 0
        self.ready_at, self.value = None, 0x0550
        self.state, self.bits, self.send = "off", [], []

    def pads(self):
        self.t += 1
        if self.away:
            return ~self.pull & ~self.chip.pads_oe & 1 << self.pad
        low = self.master_low()
        if low and not self.was_low:
            self.fall = self.t
            if self.state == "send" and self.send and not self.send.pop(0):
                self.hold_from, self.hold_until = self.t, self.t + 30
        if self.was_low and not low:
            width = self.t - self.fall
            if width >= 480:
                self.state, self.bits = "rom", []
                self.hold_from, self.hold_until = self.t + 30, self.t + 150
            elif self.state in ("rom", "function"):
                self.bits.append(int(width < 15))
                if len(self.bits) == 8:
                    self.command(sum(b << k for k, b in enumerate(self.bits)))
                    self.bits = []
        self.was_low = low
        if self.ready_at is not None and self.t >= self.ready_at:
            self.ready_at, self.value = None, self.raw
        held = self.hold_from <= self.t < self.hold_until
        return 0 if low or held else 1 << self.pad

    def command(self, code):
        if self.state == "rom" and code == 0x33:
            self.answer(self.rom)
        elif self.state == "rom":
            self.state = "function" if code == 0xCC else "off"
        elif code == 0x44:
            self.ready_at, self.state = self.t + self.convert_us, "off"
        elif code == 0xBE:
            pad = bytes([self.value & 255, self.value >> 8, 0x4B, 0x46, 0x7F, 0xFF, 0x0C, 0x10])
            pad += bytes([crc8(pad)])
            self.answer(bytes([pad[0] ^ self.damage]) + pad[1:])
        else:
            self.state = "off"

    def answer(self, data):
        self.state, self.send = "send", [(byte >> k) & 1 for byte in data for k in range(8)]


class LedAndReceiver(Part):
    """An infrared LED and a demodulating receiver that sees it: low once
    six periods of the carrier have come, high six periods after the last.
    path: False if something is in the way. noise: a level per clock that
    is there without the LED."""

    def __init__(self, led, receiver, path=True, wave=()):
        self.led, self.receiver, self.path = led, receiver, path
        self.t, self.edges, self.was, self.wave = 0, [], 0, wave
        self.level, self.playing, self.at = 1, False, 0

    def pads(self):
        self.t += 1
        self.at += self.playing
        now = self.out(self.led)
        if now and not self.was and self.path:
            self.edges = self.edges[-6:] + [self.t]
        self.was = now
        period = self.clk_hz / 38000
        recent = [e for e in self.edges if self.t - e < 7 * period]
        self.level = 0 if len(recent) >= 6 or (self.level == 0 and recent) else 1
        outside = self.wave[self.at] if self.at < len(self.wave) else 1
        return (self.level & outside) << self.receiver


def nec_wave(frames, clk_hz, gap_ms=40):
    """What a receiver module gives for a remote control: NEC frames, each
    followed by one repeat code, as a level per clock."""
    out = []

    def add(level, us):
        out.extend([level] * round(us * clk_hz / 1e6))
    add(1, 25000)
    for word in frames:
        add(0, 9000)
        add(1, 4500)
        for k in range(32):
            add(0, 562.5)
            add(1, 1687.5 if (word >> k) & 1 else 562.5)
        add(0, 562.5)
        add(1, 1000 * gap_ms)
        for level, us in ((0, 9000), (1, 2250), (0, 562.5), (1, 1000 * gap_ms)):
            add(level, us)
    return out


class Knob(Part):
    """A KY-040: both contacts open (high) at rest, four changes a click,
    CLK first when turned clockwise. path: positions, one every step_us. The
    contact that moves bounces three times."""

    def __init__(self, dt, clk, path, step_us=300, bounce_us=8):
        self.dt, self.clk, self.path, self.step, self.bounce = dt, clk, path, step_us, bounce_us
        self.t = 0
        self.turning = False

    def contacts(self, position):
        clk, dt = ((1, 1), (0, 1), (0, 0), (1, 0))[position % 4]
        return clk << self.clk | dt << self.dt

    def pads(self):
        if not self.turning:
            return self.contacts(0)
        k, into = divmod(self.t * 1000000 // self.clk_hz, self.step)
        self.t += 1
        if k >= len(self.path):
            return self.contacts(self.path[-1])
        before = self.path[k - 1] if k else 0
        settled = into >= 6 * self.bounce or (into // self.bounce) % 2 == 0
        return self.contacts(self.path[k] if settled else before)


class Scale(Part):
    """An HX711: DOUT low says a conversion is ready, 24 bits on the rising
    clock edges, one to three clocks more choose the next channel. weigh():
    the count of the next conversion."""

    def __init__(self, dout, clock, weigh, every_us=600):
        self.dout, self.clock, self.weigh, self.every = dout, clock, weigh, every_us
        self.t, self.was, self.ready_at, self.edges, self.level, self.high = 0, 0, 0, 0, 1, 0

    def pads(self):
        self.t += 1
        now = self.out(self.clock)
        if self.edges == 0 and self.t >= self.ready_at:
            if self.level:
                self.word, self.level = self.weigh() & 0xFFFFFF, 0
        if now and not self.was:
            assert self.level == 0 or self.edges, "a clock before the converter was ready"
            self.edges += 1
            self.level = (self.word >> (24 - self.edges)) & 1 if self.edges <= 24 else 1
        self.high = self.high + 1 if now else 0
        assert self.high * 1e6 / self.clk_hz < 50, "the converter would switch itself off"
        if not now and self.edges >= 25:
            self.edges, self.ready_at = 0, self.t + self.every * self.clk_hz // 1000000
            self.level = 1
        self.was = now
        return self.level << self.dout


class CanAdapter(Part):
    """The laptop's adapter on the bus: mimic.peers_can.Node, which listens,
    acknowledges and sends as the CAN specification says. reply(): what the
    laptop makes of a frame."""

    def __init__(self, txd, rxd, clocks, reply, ack=True, wait_bits=40, there=True, delay=0):
        from mimic import peers_can
        self.node = peers_can.Node(clocks, ack=ack)
        self.txd, self.rxd, self.reply, self.there = txd, rxd, reply, there
        self.level, self.done, self.t, self.due = 1, 0, 0, []
        self.wait = wait_bits * clocks
        self.rx = [1] * delay                           # clocks from TXD through the transceiver to RXD

    def pads(self):
        self.t += 1
        ours = 0 if self.out(self.txd) == 0 else 1      # (TXD has a pull-up in the transceiver)
        theirs = self.node.clock(self.level) if self.there else 1
        self.level = ours & theirs
        if len(self.node.heard) > self.done:
            ident, data, _ = self.node.heard[self.done]
            self.done += 1
            answer = self.reply(ident, data)
            if answer:
                self.due.append((self.t + self.wait, answer))
        if self.due and self.t >= self.due[0][0]:
            self.node.send(*self.due.pop(0)[1])
        self.rx.append(self.level)
        return self.rx.pop(0) << self.rxd | ours << self.txd


class Pair(Part):
    """An RS-485 pair with a MAX3485 and either a second receiver or a USB
    adapter. The first module drives while its joined DE and /RE are high.
    talk(byte): called with every byte the laptop's port reads; what it
    returns is sent, None in it being a break of 176 us. bits: a character's
    length on the wire, stop bits included. think_us: the laptop's own delay."""

    def __init__(self, di, ro, de, baud, talk=None, stop_bits=1, broken=False, think_us=0, ro2=None):
        self.di, self.ro, self.de, self.baud = di, ro, de, baud
        self.ro2 = ro2
        self.talk, self.stop, self.broken = talk, stop_bits, broken
        self.t, self.start, self.waves, self.sending = 0, None, [], []
        self.collisions, self.think = 0, think_us

    def pads(self):
        self.t += 1
        bit = self.clk_hz / self.baud
        driving = self.out(self.de)
        mine = self.out(self.di) if driving and not self.broken else None
        theirs = self.sending.pop() if self.sending else None
        if mine is not None and theirs is not None:
            self.collisions += 1
        level = mine if mine is not None else theirs if theirs is not None else 1     # the bias resistors
        if self.talk and theirs is None:
            self.hear(level, bit)
        # Joined DE and /RE disable local reception during TX. The 10 kΩ pull-up holds RO high.
        out = (1 if driving else level) << self.ro
        if self.ro2 is not None:  # second enable grounded
            out |= level << self.ro2
        return out

    def hear(self, level, bit):
        if self.start is None:
            if level == 0:
                self.start, self.got = self.t, []
            return
        if self.t - self.start >= (len(self.got) + 1.5) * bit:
            self.got.append(level)
        if len(self.got) == 9:
            byte = sum(b << k for k, b in enumerate(self.got[:8]))
            if self.got[8] or not byte:                 # a break: one zero, and wait for its end
                if not self.got[8] and level == 0:
                    self.got.pop()
                    self.start += bit
                    return
                self.start = None
                self.send(self.talk(byte), bit)

    def send(self, data, bit):
        if not data:
            return
        quiet = max(38, self.think * self.baud / 1e6)   # at least three and a half characters, as Modbus asks
        wave, at = [None] * round(quiet * bit), 0.0
        for byte in data:
            levels = [0] * 44 + [1] * 4 if byte is None else (
                [0] + [(byte >> k) & 1 for k in range(8)] + [1] * self.stop)
            for level in levels:
                at += bit
                wave += [level] * (round(at + quiet * bit) - len(wave))
        self.sending = wave[::-1]


class Converter(Part):
    """A PCM5102 and the Pico's analog input behind it: I2S as its data sheet
    says, data taken on the rising bit clock, the first bit one clock after
    the left/right clock has changed. heard: the left samples, in order."""

    def __init__(self, bck, lrck, din, dead=False):
        self.bck, self.lrck, self.din, self.dead = bck, lrck, din, dead
        self.was, self.side, self.bits = 0, None, []
        self.left, self.right, self.clocks = [], [], []
        self.t = 0

    def pads(self):
        self.t += 1
        now = self.out(self.bck)
        if now and not self.was:
            side = self.out(self.lrck)
            self.bits.append(self.out(self.din))
            if self.side is not None and side != self.side:
                if len(self.bits) == 16:                # (this bit is the last one of the side before)
                    word = int("".join(map(str, self.bits)), 2)
                    (self.right if self.side else self.left).append(word - 65536 if word >> 15 else word)
                self.bits = []
            self.side = side
        self.was = now
        return 0

    def adc(self, rate):
        """What pico_adc would give: the newest samples, eight thousand a
        second, as a voltage around the middle of its range."""
        def sample(count, period_us):
            step = rate * period_us // 1000000
            if self.dead:
                return [32768 + k % 5 for k in range(count)]
            newest = self.left[-count * step:]
            return [32768 + v for v in newest[::step]]
        return sample


class Phy(Part):
    """A LAN8720 on MDIO: 32 clocks of ones, then a frame, sampled on the
    rising MDC. Answers change after the rising edge."""

    def __init__(self, mdc, mdio, address=1, identity=(0x0007, 0xC0F1), stuck=0):
        self.mdc, self.mdio, self.address, self.stuck = mdc, mdio, address, stuck
        self.registers = {2: identity[0], 3: identity[1], 4: 0x01E1}
        self.was, self.bits, self.ones, self.reply, self.level = 0, None, 0, [], 1

    def pads(self):
        now = self.out(self.mdc)
        if now and not self.was:
            bit = self.out(self.mdio)
            bit = self.level if bit is None else bit
            if self.reply:
                self.level = self.reply.pop(0)
            elif self.level == 0 or self.bits is None:
                self.level = 1
            if self.bits is None:
                if bit:
                    self.ones += 1
                elif self.ones >= 32:
                    self.bits = "0"
                else:
                    self.ones = 0
            else:
                self.bits += str(bit)
                mine = int(self.bits[4:9], 2) == self.address if len(self.bits) >= 9 else False
                register = int(self.bits[9:14], 2) if len(self.bits) >= 14 else 0
                if len(self.bits) == 15 and self.bits[2:4] == "10" and mine:
                    value = self.registers.get(register, 0xFFFF)
                    self.level, self.reply = 0, [(value >> k) & 1 for k in range(15, -1, -1)]
                if len(self.bits) == 32:
                    if self.bits[2:4] == "01" and mine and register == 4:
                        self.registers[4] = int(self.bits[16:], 2) & ~self.stuck
                    self.bits, self.ones = None, 0
        self.was = now
        return self.level << self.mdio


class TextDisplay(Part):
    """An HD44780 with its data wires on pads 0 to 3, then RS, R/W and E. It
    takes nibbles on the falling E and shows them while E is high."""

    def __init__(self, one_way=False):
        self.was, self.wide, self.half, self.memory, self.at = 0, True, None, {}, 0
        self.one_way, self.on, self.t, self.busy = one_way, False, 0, 0
        self.first = True

    def pads(self):
        self.t += 1
        pads = self.chip.pads_out
        e, rs, read, level = (pads >> 6) & 1, (pads >> 4) & 1, (pads >> 5) & 1, 0
        if read and e and not self.one_way:
            assert not self.chip.pads_oe & 15, "both ends drive the data wires"
            value = self.memory.get(self.at, 32) if rs else self.at
            level = value >> 4 if self.first else value & 15
        if self.was and not e:
            if read:
                if not self.first and rs:
                    self.at += 1
                self.first = not self.first
            else:
                self.first = True
                self.nibble(pads & 15, rs)
        self.was = e
        return level

    def nibble(self, value, rs):
        if self.wide:                                   # still eight wires: the low four read as whatever they are
            self.wide = value != 2
            return
        if self.half is None:
            self.half = value
            return
        byte, self.half = self.half << 4 | value, None
        if rs:
            self.memory[self.at] = byte
            self.at += 1
        elif byte & 0x80:
            self.at = byte & 0x7F
        elif byte == 1:
            self.memory, self.at = {}, 0
        elif byte & 0xF8 == 8:
            self.on = bool(byte & 4)


class ClockedLeds(Part):
    """APA102: every LED swallows the first frame that begins with a 1 after
    32 zeros, gives zeros in its place and passes on the rest, with the
    clock turned round and so half a clock later."""

    def __init__(self, data, clock, back, leds):
        self.data, self.clock, self.back, self.leds = data, clock, back, leds
        self.was, self.zeros, self.taken, self.shown = 0, 0, 0, []
        self.word, self.level = 0, 0

    def pads(self):
        now = self.out(self.clock)
        if now and not self.was:
            bit = self.out(self.data)
            if self.taken < 32 * self.leds and (self.taken or self.zeros >= 32 and bit):
                self.word, self.taken, self.level = self.word << 1 | bit, self.taken + 1, 0
                if self.taken % 32 == 0:
                    self.shown.append(self.word & 0xFFFFFFFF)
            else:
                self.zeros, self.level = self.zeros + 1, bit
        self.was = now
        clock = now ^ (self.leds & 1)
        return self.level << self.back | clock << self.back + 1


class Keyboard(Part):
    """A PS/2 keyboard typing scan codes: each byte a start bit, eight bits,
    odd parity and a stop bit, the clock low for 40 us of each 80."""

    def __init__(self, data, codes, damage=None):
        self.data, self.wave, self.t = data, [], 0
        for n, code in enumerate(codes):
            bits = [0] + [(code >> k) & 1 for k in range(8)]
            bits += [1 - sum(bits) % 2, 1]
            if n == damage:
                bits[9] ^= 1
            self.wave += [3] * 400
            for bit in bits:
                self.wave += [2 | bit] * 20 + [bit] * 40 + [2 | bit] * 20
        self.typing = False

    def pads(self):
        if self.typing:
            self.t += 1
        us = self.t * 1000000 // self.clk_hz
        level = self.wave[us] if us < len(self.wave) else 3
        return level << self.data
