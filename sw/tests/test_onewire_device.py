"""The chip as a 1-Wire device (sw/examples/onewire_device.pio), read by
Raspberry Pi's own 1-Wire master program on another machine of the same
chip, on one modelled wire with a pull-up. The master is driven the way
its C library drives it (ow_reset, ow_send, ow_read)."""
import pytest

import sigrok
from mimic import isa
from mimic.asm import assemble
from mimic.drivers.onewire_device import OneWireDevice, crc8, rom_code
from util import EXAMPLES, Bench, official, start

DEV, MASTER = 5, 3                               # the device's pad and the master's, joined by the wire
CLK = 1e6                                        # a clock is a microsecond
PROGS = assemble((EXAMPLES / "onewire_device.pio").read_text())
ROM = rom_code(0x01, 0x0000123456AB)


class Wire:
    """One wire with a pull-up: low while any pad pulls it low. `hold`: a
    function of the clock that says whether something else holds it low."""

    def __init__(self, rom=ROM, master_tick=1, hold=None, bits=8, clk=CLK):
        self.level, self.hold = [], hold
        self.b = b = Bench(pads=self.pads)
        self.dev = OneWireDevice(b.host, 0, PROGS, DEV, clk, rom)
        self.prog = official("onewire/onewire_library/onewire_library.pio", "onewire")
        b.host.sm_set_pins(2, 0, 1 << MASTER)
        start(b, self.prog, sm=2, pc=self.prog.public["fetch_bit"], in_shift=(True, True, bits),
              out_shift=(True, True, bits), in_pins=(MASTER,), sideset_pins=(MASTER,), clkdiv_int_frac=(master_tick,))
        self.tick = master_tick
        b.run(50)

    def pads(self):
        b = getattr(self, "b", None)
        low = False
        if b is not None and b.oe:
            out, oe = b.out[-1], b.oe[-1]
            low = any((oe >> p) & 1 and not (out >> p) & 1 for p in (DEV, MASTER))
            self.pulls = tuple(bool((oe >> p) & 1) for p in (DEV, MASTER))
        if self.hold is not None and self.hold(len(self.level)):
            low = True
        self.level.append(0 if low else 1)
        return 0 if low else (1 << DEV) | (1 << MASTER)

    # ---- the master, as onewire_library.c drives it ----
    def reset(self):
        """ow_reset(): True if something answered with a presence pulse."""
        b = self.b
        b.host.sm_exec(2, isa.encode_jmp(isa.JMP_ALWAYS, self.prog.public["reset_bus"]))
        b.run(1200 * self.tick)
        return b.host.get(2) & 1 == 0

    def send(self, byte):
        self.b.host.put(2, byte)
        self.b.run(8 * 75 * self.tick)
        self.b.host.get(2)                       # (every slot also shifts a bit in)

    def read(self, n):
        got = bytearray()
        for _ in range(n):
            self.b.host.put(2, 0xFF)             # ow_read(): write ones, see what comes back
            self.b.run(8 * 75 * self.tick)
            got.append(self.b.host.get(2) >> 24)
        return bytes(got)


def test_the_rom_code_has_its_crc():
    assert len(ROM) == 8 and ROM[0] == 0x01 and ROM[1:7] == bytes.fromhex("ab5634120000")
    assert crc8(ROM) == 0                        # the CRC of a code with its CRC is 0
    assert crc8(bytes.fromhex("02 1c b8 01 00 00 00")) == 0xA2      # the worked example of Maxim's application note 27


@pytest.mark.usefixtures("pico_timing")
def test_reset_presence_and_read_rom():
    w = Wire()
    assert w.reset()
    w.send(0x33)
    assert w.read(8) == ROM
    assert w.dev.commands() == [0x33]
    assert w.read(2) == b"\xff\xff"              # after the 64 bits the device is silent
    # ... and again, from the reset
    assert w.reset()
    w.send(0x33)
    assert w.read(8) == ROM
    assert w.dev.commands() == [0x33]


@pytest.mark.usefixtures("pico_timing")
def test_the_presence_pulse_and_the_answer_are_in_time():
    w = Wire()
    mark = len(w.level)
    assert w.reset()
    wire = w.level[mark:]
    fall = wire.index(0)
    rise = wire.index(1, fall)
    assert rise - fall == 480                    # the master's reset
    low = wire.index(0, rise)
    high = wire.index(1, low)
    assert 15 <= low - rise <= 60                # the device waits 15 to 60 us ...
    assert 60 <= high - low <= 240               # ... and pulls low for 60 to 240
    w.send(0x33)
    mark = len(w.level)
    byte = w.read(1)[0]
    wire = w.level[mark:]
    starts = [k for k in range(1, len(wire)) if wire[k - 1] and not wire[k]]
    assert len(starts) == 8
    for k, s in enumerate(starts):
        width = wire.index(1, s) - s
        if (byte >> k) & 1:
            assert width == 6                    # a 1: only the master's own pull
        else:
            assert all(v == 0 for v in wire[s:s + 30])       # a 0: never let go between the master's pull and ours,
            assert 30 <= width <= 45                         # held past the 15 us where a master looks, gone before the slot ends


@pytest.mark.usefixtures("pico_timing")
def test_other_commands_are_passed_on_and_not_answered():
    w = Wire()
    assert w.reset()
    w.send(0xCC)                                 # SKIP ROM, then a function command: not this device's business
    w.send(0xBE)
    assert w.read(2) == b"\xff\xff"
    assert w.dev.commands() == [0xCC]            # the first byte after a reset is the command; the rest is not looked at
    assert w.reset()
    w.send(0xF0)                                 # SEARCH ROM: not done
    assert w.read(1) == b"\xff"
    assert w.dev.commands() == [0xF0]


@pytest.mark.usefixtures("pico_timing")
def test_a_reset_in_the_middle_of_the_code():
    w = Wire()
    assert w.reset()
    w.send(0x33)
    assert w.read(3) == ROM[:3]
    assert w.reset()                             # the master has seen enough
    w.send(0x33)
    assert w.read(8) == ROM                      # from the first byte again
    assert w.reset()
    w.send(0x33)
    w.b.host.put(2, 0x07)                        # three read slots, then the master writes zeros: half a byte and a reset
    w.b.run(8 * 75)
    w.b.host.get(2)
    assert w.reset()
    w.send(0x33)
    assert w.read(8) == ROM


@pytest.mark.usefixtures("pico_timing")
def test_a_reset_in_the_middle_of_a_command():
    w = Wire()
    assert w.reset()
    w.b.host.put(2, 0x03)                        # the master starts a command ...
    w.b.run(4 * 70)                              # ... and four bits in, resets
    w.b.host.sm_restart(1 << 2)
    w.b.host.sm_clear_fifos(2)
    assert w.reset()
    w.send(0x33)
    assert w.read(8) == ROM
    assert w.dev.commands() == [0x33]


@pytest.mark.usefixtures("pico_timing")
def test_a_master_that_pauses_between_bits():
    """Nothing says how long a master may take between two slots. Here it
    takes a millisecond after every one, four times the watchdog's 256 us,
    in the command and in the code. (The master's machine is set to words
    of one bit, so each word it is given is one slot.)"""
    w = Wire(bits=1)
    assert w.reset()
    for k in range(8):
        w.b.host.put(2, (0x33 >> k) & 1)
        w.b.run(75 + 1000)
        w.b.host.get(2)
    assert w.dev.commands() == [0x33]
    got = 0
    for k in range(64):
        w.b.host.put(2, 1)                       # a read slot
        w.b.run(75 + 1000)
        got |= (w.b.host.get(2) >> 31) << k
    assert got.to_bytes(8, "little") == ROM


@pytest.mark.usefixtures("pico_timing")
def test_a_wire_stuck_low_and_let_go_is_a_reset():
    """Something shorts the wire for two milliseconds while the device is
    in the middle of its code: afterwards it gives a presence pulse, like
    after any reset, and answers again."""
    box = {}
    w = Wire(hold=lambda t: box.get("from", 1 << 60) <= t < box.get("from", 0) + 2000)
    assert w.reset()
    w.send(0x33)
    assert w.read(2) == ROM[:2]
    box["from"] = len(w.level) + 10
    w.b.run(2400)
    wire = w.level[box["from"] + 2000:]
    low = wire.index(0)
    assert 15 <= low <= 60 and 60 <= wire.index(1, low) - low <= 240     # a presence pulse
    w.b.run(500)
    w.send(0x33)
    assert w.read(8) == ROM


@pytest.mark.parametrize("rom", [rom_code(0x01, 0), rom_code(0x01, 0xFFFFFFFFFFFF), bytes(8), b"\xff" * 8,
                                 rom_code(0x28, 0xA55A0FF00FF0)])
@pytest.mark.usefixtures("pico_timing")
def test_any_code(rom):
    w = Wire(rom=rom)
    assert w.reset()
    w.send(0x33)
    assert w.read(8) == rom


@pytest.mark.skipif(not sigrok.HAVE, reason="sigrok-cli is not installed")
@pytest.mark.usefixtures("pico_timing")
def test_read_by_sigrok():
    """sigrok's 1-Wire decoders, written by other people, on the wire: the
    link layer finds reset, presence and bits, the network layer names the
    command and prints the code it read."""
    w = Wire()
    mark = len(w.level)
    assert w.reset()
    w.send(0x33)
    assert w.read(8) == ROM
    out = sigrok.decode(w.level[mark:], 1_000_000, "onewire_link:owr=0,onewire_network", channels=1, idle=1, lead=10)
    out = [x for x in out if not x.startswith("Bit")]
    assert out[:4] == ["Reset", "Presence: true", "Reset/presence: true", "ROM command: 0x33 'Read ROM'"], out
    assert out[4].lower().replace(" ", "") == "rom:0x%016x" % int.from_bytes(ROM, "little"), out


# ---- to the clock ---------------------------------------------------------------------
# Raspberry Pi's master is one master: 70 us to a slot, 6 us of low to start
# one. A 1-Wire device has to take whatever the protocol allows, so here the
# master is a list of lows on the wire, each as long and as soon as wanted.
# Every number below is where the limit was found; a tick more or less
# anywhere in the two programs moves one of them (tests/plant_program_faults.py).
class Script:
    """Lows on the wire, clock by clock from where it is started."""

    def __init__(self):
        self.lows, self.t, self.looks = [], 0, []

    def low(self, clocks):
        self.lows.append((self.t, self.t + clocks))
        self.t += clocks
        return self

    def high(self, clocks):
        self.t += clocks
        return self

    def reset(self, low=480, high=480):
        return self.low(low).high(high)

    def write(self, byte, slot=70, low_one=6, low_zero=60):
        for k in range(8):
            low = low_one if (byte >> k) & 1 else low_zero
            self.low(low).high(slot - low)
        return self

    def read(self, bits, slot=70, low=6):
        """Read slots; the master looks 15 us after each begins."""
        for _ in range(bits):
            self.looks.append(self.t + 15)
            self.low(low).high(slot - low)
        return self

    def run(self, rom=ROM, tail=600, per_us=1):
        """Play it; returns (the wire, a sample a microsecond from the
        script's first, and the Wire). per_us: clocks to a microsecond."""
        box = {}

        def hold(t):
            t = (t - box.get("at", 1 << 60)) / per_us
            return any(a <= t < b for a, b in self.lows)
        w = Wire(rom=rom, hold=hold, clk=per_us * CLK, master_tick=per_us)
        box["at"] = len(w.level) + 7
        w.b.run((self.t + tail) * per_us)
        wire = w.level[box["at"]::per_us]
        self.got = sum(wire[t] << k for k, t in enumerate(self.looks))
        return wire, w


def lowest(passes, values):
    """The first of `values` (ascending) for which `passes` holds; from
    there on it must hold for all of them."""
    results = [bool(passes(v)) for v in values]
    first = results.index(True)
    assert all(results[first:]), list(zip(values, results))
    return values[first]


def test_the_presence_pulse_to_the_clock():
    wire, _ = Script().reset().run()
    low = wire.index(0, 480)
    assert (low - 480, wire.index(1, low) - low) == (37, 120)


def test_an_answer_to_the_clock():
    s = Script().reset().write(0x33).read(64)
    wire, _ = s.run(rom=bytes(8))                # all zeros: the device pulls in every slot
    at = [t - 15 for t in s.looks]
    assert [wire.index(1, t) - t for t in at] == [34] * 64         # low until 34 us into the slot,
    assert all(0 not in wire[t + 34:t + 70] for t in at)           # then not again till the next,
    assert s.got == 0                                              # and no gap between the master's low and the device's


def test_how_long_a_low_is_still_a_one():
    """The command's bits are looked at 26 to 30 us into a slot. A master's 1
    may hold the wire for up to 15 us; its 0 holds it for 60 or more."""
    def reads_zero(low):
        s = Script().reset()
        for k in range(8):                       # 0xFF, with the swept slot as bit 3
            s.low(low if k == 3 else 6).high(100)
        _, w = s.run()
        got = w.dev.commands()
        assert got in ([0xFF], [0xF7]), got
        return got == [0xF7]
    assert lowest(reads_zero, list(range(16, 40))) == 27


def test_how_soon_the_next_slot_may_begin():
    """After a 0 the wire has to rest before the next slot. The protocol
    says 1 us at least; this device needs 2 (its command machine's tick),
    which is a limit of it. The command 0x33 with its slots moved together."""
    def taken(rest):
        s = Script().reset()
        for k in range(8):
            bit = (0x33 >> k) & 1
            s.low(6 if bit else 60).high(rest if not bit else 64)
        _, w = s.run()
        return w.dev.commands() == [0x33]
    assert lowest(taken, list(range(1, 12))) == 2


def test_how_soon_the_code_may_be_asked_for():
    """The first read slot straight after the command's last bit. That bit
    is a 0 for READ ROM, so the earliest moment is when its low ends."""
    def read(rest):
        s = Script().reset()
        for k in range(8):
            bit = (0x33 >> k) & 1
            s.low(6 if bit else 60).high(rest if k == 7 else 64 if bit else 10)
        s.read(64)
        s.run()
        return s.got.to_bytes(8, "little") == ROM
    assert lowest(read, list(range(1, 12))) == 1


def test_how_close_two_read_slots_may_be():
    """All 64 bits, the slots as close together as they still work: 36 us
    from one to the next, for a code of all zeros (the device's own low has
    to be over) and for a mixed one. The protocol's shortest slot is 61.
    And the master's own low may be as short as the protocol allows: 1 us."""
    def read(slot, rom, low=6):
        s = Script().reset().write(0x33).high(50).read(64, slot=slot, low=low)
        s.run(rom=rom)
        return s.got.to_bytes(8, "little") == rom
    assert lowest(lambda slot: read(slot, bytes(8)), list(range(32, 42))) == 36
    assert lowest(lambda slot: read(slot, ROM), list(range(32, 42))) == 36
    assert read(61, ROM, low=1) and read(61, bytes(8), low=1)

    # Each half of the code by itself (the two are sent by two copies of the loop), the other at its ease,
    # and with the shortest low a master may use, so that being ready a tick later would show:
    def halves(first, second):
        s = Script().reset().write(0x33).high(50)
        s.read(20, slot=first, low=1).read(20, slot=70).read(24, slot=second, low=1)
        s.run(rom=bytes(8))
        return s.got == 0
    assert lowest(lambda slot: halves(slot, 70), list(range(32, 42))) == 36
    assert lowest(lambda slot: halves(70, slot), list(range(32, 42))) == 36


def test_how_long_a_low_is_a_reset():
    """480 us is a reset by the protocol; nothing may hold the wire for more
    than 120 us otherwise. The device draws the line at 259 us while it
    watches or sends, and at 287 in the middle of a command (there the
    first 28 us of a low are spent finding out that it is not a bit)."""
    def answered(low, before):
        s = before()
        at = s.t
        s.low(low).high(400)
        wire, _ = s.run()
        return 0 in wire[at + low + 10:at + low + 200]          # a presence pulse follows
    states = {"watching": lambda: Script().reset().write(0xCC).high(30),
              "in a command": lambda: Script().reset().low(6).high(64).low(6).high(64),
              "sending": lambda: Script().reset().write(0x33).high(30).read(5).high(30)}
    found = {name: lowest(lambda low: answered(low, before), list(range(250, 295))) for name, before in states.items()}
    assert found == {"watching": 259, "in a command": 287, "sending": 259}


def test_how_short_a_one_s_low_may_be_after_a_zero():
    """A master starts a slot by pulling low for at least 1 us. The command
    machine looks every 2 us once the wire has come to rest, so after a 0
    with only 2 us of rest it needs the low of the next slot to last
    until it looks."""
    def taken(low):
        s = Script().reset()
        for k in range(8):
            bit = (0x33 >> k) & 1
            s.low(low if bit else 60).high(64 if bit else 2)
        _, w = s.run()
        return w.dev.commands() == [0x33]
    assert lowest(taken, list(range(1, 9))) == 2


def test_the_decision_is_made_inside_the_last_bit():
    """READ ROM's eighth bit is looked at 26 to 30 us into its slot, and
    the flag for the other machine is up three ticks later, 36 us in: long
    before that slot is over (60 us), so the code can be asked for at once."""
    s = Script().reset().write(0x33)
    last = s.lows[-1][0]                         # where the eighth slot begins
    box, flag = {}, []

    def hold(t):
        t -= box.get("at", 1 << 60)
        return any(a <= t < b for a, b in s.lows)
    w = Wire(hold=hold)
    box["at"] = len(w.level) + 7
    w.b.run(7)
    for _ in range(s.t + 100):
        w.b.run(1)
        flag.append((w.b.model.irq >> 4) & 1)
    assert flag.index(1) - last == 36
