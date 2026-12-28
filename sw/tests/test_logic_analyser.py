"""The logic analyser (sw/mimic/drivers/logic_analyser.py): the chip records
its own pins with a one-instruction program and the FIFO links.

The pads carry a pattern that is different at every clock, so a sample
that is missing, doubled or out of place shows."""
import pytest

from mimic import regs as R
from mimic.asm import assemble
from mimic.drivers import logic_analyser
from mimic.drivers.logic_analyser import LogicAnalyser, program, to_vcd, words_deep
from util import EXAMPLES, Bench, decode_uart, example, start


def pattern(c):
    """Sixteen pad levels for clock `c`: no two clocks near each other alike,
    and every single pad a sequence with no short period."""
    return ((c * 2654435761) >> 9) & 0xFFFF


def capture(la, b, limit=100_000):
    n = 0
    while not la.done():
        b.run(10)
        n += 10
        assert n < limit, "the queue never filled"
    return la.read()


def first_clock(samples, pins, first_pin=0, div=1, upto=600):
    """The clock at which the first sample was taken, if the samples are the
    pattern at one clock in every `div`, with none missing; else None."""
    mask = (1 << pins) - 1
    for c0 in range(upto):
        if all(s == (pattern(c0 + k * div) >> first_pin) & mask for k, s in enumerate(samples)):
            return c0
    return None


@pytest.mark.parametrize("pins", [1, 2, 3, 4, 5, 7, 8, 11, 16])
@pytest.mark.parametrize("relays", [0, 1, 2, 3])
def test_every_clock_no_sample_missing(pins, relays):
    b = Bench(pads=lambda: pattern(b.model.cycle))
    la = LogicAnalyser(b.host, 0, pins, relays=relays)
    la.arm()
    s = capture(la, b)
    assert len(s) == la.samples == (8 + 10 * relays) * (32 // pins)
    assert first_clock(s, pins) is not None


@pytest.mark.parametrize("pins,first_pin,div,relays", [
    (1, 5, 7, 3), (8, 8, 3, 2), (16, 0, 2, 3), (6, 10, 2, 1), (1, 15, 100, 0), (4, 12, 31, 3)])
def test_slower_rates_and_other_pins(pins, first_pin, div, relays):
    b = Bench(pads=lambda: pattern(b.model.cycle))
    la = LogicAnalyser(b.host, first_pin, pins, relays=relays, div=div)
    la.arm()
    s = capture(la, b, 400_000)
    assert first_clock(s, pins, first_pin, div) is not None


def test_a_divider_with_a_fraction():
    """Two and a half clocks a sample: the gaps are two and three clocks in
    turn. The pads count clocks here, so each sample tells when it was
    taken."""
    b = Bench(pads=lambda: b.model.cycle & 0xFFFF)
    la = LogicAnalyser(b.host, 0, 16, div=2.5)
    la.arm()
    s = capture(la, b)
    gaps = [(y - x) & 0xFFFF for x, y in zip(s, s[1:])]
    assert set(gaps) == {2, 3}
    assert abs(sum(gaps) / len(gaps) - 2.5) < 0.02


def test_all_32_pins():
    """A sample is a whole word: the sixteen pads, the eight IRQ flags and
    the four inside pins (CRC unit and line coder)."""
    b = Bench(pads=lambda: pattern(b.model.cycle))
    b.bus.write(R.IRQ_FORCE, 0xA5)
    la = LogicAnalyser(b.host, 0, 32, div=2)
    la.arm()
    s = capture(la, b)
    assert len(s) == 38
    assert first_clock([x & 0xFFFF for x in s], 16, div=2) is not None
    assert {(x >> 16) & 0xFF for x in s} == {0xA5}


def test_32_pins_at_every_clock_need_the_short_queue():
    b = Bench(pads=lambda: pattern(b.model.cycle))
    with pytest.raises(ValueError, match="relay"):
        LogicAnalyser(b.host, 0, 32)
    with pytest.raises(ValueError, match="relay"):
        LogicAnalyser(b.host, 0, 17, div=1.5)
    la = LogicAnalyser(b.host, 0, 32, relays=0)
    la.arm()
    s = capture(la, b)
    assert len(s) == 8
    assert first_clock([x & 0xFFFF for x in s], 16) is not None


def test_the_rule_about_relays_is_needed():
    """Refused above: a word a clock into relays that pass one every two.
    Done all the same, the sampling machine has to wait for the relays now
    and then, samples are lost at those moments, and nothing in what the
    host reads tells it so."""
    b = Bench(pads=lambda: pattern(b.model.cycle))
    la = LogicAnalyser(b.host, 0, 32, div=2)
    la.div = 1
    la.arm()
    b.run(2000)
    s = la.read()
    assert len(s) == 38
    assert first_clock([x & 0xFFFF for x in s], 16) is None


@pytest.mark.parametrize("sm,relays,words", [(0, None, 38), (1, None, 28), (2, None, 18), (3, None, 8),
                                             (1, 1, 18), (2, 0, 8)])
def test_any_machine_can_sample(sm, relays, words):
    b = Bench(pads=lambda: pattern(b.model.cycle))
    la = LogicAnalyser(b.host, 0, 8, sm=sm, relays=relays)
    assert la.words == words
    la.arm()
    s = capture(la, b)
    assert len(s) == words * 4 and first_clock(s, 8) is not None
    with pytest.raises(ValueError):
        LogicAnalyser(b.host, 0, 8, sm=sm, relays=4 - sm)


# ---- triggers ---------------------------------------------------------------
class Line:
    """The pattern on pads 0 to 7 and one pad under the test's control."""

    def __init__(self, pin=9, level=0):
        self.pin, self.level = pin, level
        self.b = Bench(pads=self.pads)

    def pads(self):
        return (pattern(self.b.model.cycle) & 0xFF) | (self.level << self.pin)

    def set(self, level, clocks=50):
        self.level = level
        self.at = self.b.model.cycle             # the first clock with the new level
        self.b.run(clocks)


@pytest.mark.parametrize("trigger,before,to", [("high", 0, 1), ("low", 1, 0), ("rising", 0, 1), ("falling", 1, 0)])
def test_trigger(trigger, before, to):
    w = Line(level=before)
    la = LogicAnalyser(w.b.host, 0, 8)
    la.arm(trigger, w.pin)
    w.b.run(3000)                                # far longer than the queue
    assert not la.triggered() and not la.done()
    w.set(to)
    assert la.triggered()
    s = capture(la, w.b)
    # The chip sees a pad two clocks late (the synchroniser). The WAIT ends
    # on the clock it sees the new level, the first sample is taken on the
    # next, and that sample is two clocks old as well. So the recording
    # begins with the pads as they were one clock after the trigger changed.
    assert first_clock(s, 8, upto=w.b.model.cycle) == w.at + 1


def test_a_level_that_is_there_already_starts_at_once():
    w = Line(level=1)
    la = LogicAnalyser(w.b.host, 0, 8)
    la.arm("high", w.pin)
    w.b.run(4)
    assert la.triggered()


@pytest.mark.parametrize("trigger,levels", [("rising", (1, 1)), ("falling", (0, 0)),
                                            ("rising", (1, 0)), ("falling", (0, 1))])
def test_an_edge_trigger_wants_the_change(trigger, levels):
    """The level asked for is not enough, nor is the wrong edge."""
    w = Line(level=levels[0])
    la = LogicAnalyser(w.b.host, 0, 8)
    la.arm(trigger, w.pin)
    w.b.run(200)
    w.set(levels[1], 200)
    assert not la.triggered()
    w.set(1 - levels[1])
    if levels[0] == levels[1]:                   # now the level it waits to leave from ...
        assert not la.triggered()
        w.set(levels[1])                         # ... and now the edge
    assert la.triggered()


def test_trigger_on_an_irq_flag():
    """Pins 16 to 23 are the IRQ flags: recording starts when a machine (or,
    here, the host) raises flag 6, and the flags themselves are recorded."""
    b = Bench(pads=lambda: pattern(b.model.cycle))
    la = LogicAnalyser(b.host, 16, 8, relays=2)
    la.arm("high", 16 + 6)
    b.run(500)
    assert not la.triggered()
    b.bus.write(R.IRQ_FORCE, 1 << 6)
    b.run(20)
    b.bus.write(R.IRQ_FORCE, 1 << 1)
    b.run(20)
    b.bus.write(R.IRQ, 1 << 6)
    s = capture(la, b)
    changes = [s[0]] + [y for x, y in zip(s, s[1:]) if x != y]
    assert changes == [0x40, 0x42, 0x02]


def test_the_program_file_is_what_the_driver_builds():
    shown = assemble((EXAMPLES / "logic_analyser.pio").read_text())["logic_analyser"]
    built = program(1, "falling", 0)
    assert built.instructions == shown.instructions
    assert (built.wrap_target, built.wrap) == (shown.wrap_target, shown.wrap)
    relay = assemble((EXAMPLES / "ethernet_tx.pio").read_text())["relay"]
    assert logic_analyser.RELAY.instructions == relay.instructions
    assert (logic_analyser.RELAY.wrap_target, logic_analyser.RELAY.wrap) == (relay.wrap_target, relay.wrap)
    assert program(32).instructions == assemble(".program p\n in pins, 32\n")["p"].instructions


def test_bad_settings_are_refused():
    b = Bench()
    for bad in [dict(pins=0), dict(pins=33)]:
        with pytest.raises(ValueError):
            LogicAnalyser(b.host, 0, **bad)
    la = LogicAnalyser(b.host, 0, 1)
    with pytest.raises(ValueError):
        la.arm("sometimes", 3)
    with pytest.raises(ValueError):
        la.arm("high", 32)
    with pytest.raises(RuntimeError):
        la.read()


# ---- as it is used ----------------------------------------------------------
def test_twice_in_a_row_and_the_queue_is_left_empty():
    b = Bench(pads=lambda: pattern(b.model.cycle))
    la = LogicAnalyser(b.host, 0, 4)
    starts = []
    for _ in range(3):
        la.arm()
        s = capture(la, b)
        starts.append(first_clock(s, 4, upto=b.model.cycle))
        assert starts[-1] is not None
        b.run(50)
        assert b.bus.read(R.FLEVEL) == 0
        assert not la.done()
    assert starts[0] < starts[1] < starts[2]


def test_stop_gives_the_machines_back():
    b = Bench(pads=lambda: pattern(b.model.cycle))
    la = LogicAnalyser(b.host, 0, 1)
    la.arm("high", 9)
    la.stop()
    assert b.bus.read(R.CTRL) & 0xF == 0
    assert not la.done() and not la.triggered()


def test_a_host_that_is_slow_and_on_the_real_bus():
    """Through the SPI port, as on the chip, and the host looks only now and
    then. The words wait for it."""
    b = Bench(pads=lambda: pattern(b.model.cycle), spi=True)
    la = LogicAnalyser(b.host, 0, 8)
    la.arm()
    b.run(5000)
    assert la.done()
    b.run(5000)
    s = la.read()
    assert len(s) == 152 and first_clock(s, 8, upto=b.model.cycle) is not None


def test_machines_not_used_carry_on():
    """One relay only: machines 2 and 3 keep doing what they did. Here a UART
    transmitter on machine 3 sends while machine 0 records the line it sends
    on (the chip's loopback is the wire), starting at the start bit."""
    b = Bench()
    b.bus.write(R.SYSCFG, 1)
    TX = 4
    start(b, example("uart_tx"), 3, out_pins=(TX, 1), sideset_pins=(TX,),
          out_shift=(True, False, 32), clkdiv_int_frac=(2,))
    b.host.sm_set_pindirs(3, 1 << TX, 1 << TX)
    b.run(100)
    la = LogicAnalyser(b.host, TX, 1, relays=1)        # 576 samples: three bytes at 16 clocks a bit
    la.arm("falling", TX)
    for byte in b"\xa5Mi":
        b.host.put(3, byte)
    s = capture(la, b)
    assert bytes(decode_uart([1, 1] + s, 16)) == b"\xa5Mi"
    # The recording agrees with the bench's own record of the pad.
    wave = b.wave(TX)
    assert any(wave[k:k + len(s)] == s for k in range(len(wave) - len(s) + 1))
    assert b.bus.read(R.CTRL) & 0b1000


@pytest.mark.usefixtures("pico_timing")
def test_an_i2c_transfer_recorded_and_decoded():
    """Raspberry Pi's I2C controller on machine 3 writes a byte to a modelled
    target. Machine 0 records SDA and SCL from the START on (SDA falling),
    every second clock, and the I2C decoder reads the recording as it reads
    the wires themselves."""
    from mimic.drivers.i2c import I2CMaster
    from mimic.peers import I2CSlave, decode_i2c
    from util import official
    SDA, SCL, ADDR = 2, 3, 0x50
    target = I2CSlave(ADDR)
    wires = []

    def pads():
        out, oe = b.model.pads_out, b.model.pads_oe
        sda = (out >> SDA & 1 if oe >> SDA & 1 else 1) & target.sda_out
        scl = (out >> SCL & 1 if oe >> SCL & 1 else 1) & target.scl_out
        target.step(scl, sda)
        wires.append((scl, sda))
        return (sda << SDA) | (scl << SCL)
    b = Bench(pads=pads)
    controller = I2CMaster(b.host, 3, official("i2c/i2c.pio", "i2c"),
                           official("i2c/i2c.pio", "set_scl_sda"), SDA)
    b.run(100)
    la = LogicAnalyser(b.host, SDA, 2, relays=2, div=2)     # 448 samples, 896 clocks
    la.arm("falling", SDA)
    b.run(300)
    assert not la.triggered()                               # a quiet bus: nothing recorded
    del wires[:-1]
    assert controller.write_blocking(ADDR, [0xA7]) == 0
    s = capture(la, b)
    seen = decode_i2c([1] + [x >> 1 for x in s], [1] + [x & 1 for x in s])   # (before the trigger: both high)
    assert seen == ["S", (ADDR << 1, True), (0xA7, True), "P"]
    assert seen == decode_i2c([w[0] for w in wires], [w[1] for w in wires])


def test_eight_pins_of_a_running_chip():
    """Machine 3 drives a counter on pads 8 to 15 (`mov pins, x` and a jump);
    machine 0 records the eight pads through the loopback, every clock."""
    b = Bench()
    b.bus.write(R.SYSCFG, 1)
    start(b, ".program count\ntop:\n mov pins, x\n jmp x-- top\n", 3,
          out_pins=(8, 8))
    b.host.sm_set_pindirs(3, 0xFF00, 0xFF00)
    la = LogicAnalyser(b.host, 8, 8, relays=2)
    la.arm("rising", 15)                                    # the counter passing from 0 to 0xFF
    s = capture(la, b)
    # Each count lasts two clocks; the recording begins one clock after the
    # trigger changed, that is with the second clock of 0xFF.
    assert s == [(0xFF - (k + 1) // 2) & 0xFF for k in range(len(s))]


def test_vcd():
    text = to_vcd([0, 1, 1, 3, 2, 2], pins=2, period_ns=25, names={5: "sda"}, first_pin=4)
    lines = text.splitlines()
    assert "$var wire 1 ! pin4 $end" in lines and "$var wire 1 # sda $end" in lines
    body = lines[lines.index("$enddefinitions $end") + 1:]
    assert body == ["#0", "0!", "0#", "#25", "1!", "#75", "1#", "#100", "0!", "#150"]


def test_words_deep():
    assert [words_deep(r) for r in range(4)] == [8, 18, 28, 38]
