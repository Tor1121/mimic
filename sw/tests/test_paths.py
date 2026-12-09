"""mimic/paths.py: the ticks a program can take from one instruction to
another, worked out from the program; held against what the model does."""
import importlib.util
import pathlib
import random

import pytest

import test_usb_device as tu
from mimic import sim as simmod
from mimic.asm import assemble, assemble_one
from mimic.host import SMConfig
from mimic.paths import Recorder, Unsupported, measured, span
from util import Bench

EXAMPLES = pathlib.Path(__file__).resolve().parents[1] / "examples"
USB = assemble((EXAMPLES / "usb_device.pio").read_text())
BIT = tu.BIT                                     # clocks in a bit time of the chip


def prog(text):
    return assemble_one(".program t\n" + text)


def test_a_straight_line_is_its_instructions_and_their_delays():
    p = prog(" nop\n nop [3]\n set pins, 1 [2]\n nop\n")
    r = span(p, 0, 3)
    assert (r.least, r.most, r.ways) == (1 + 4 + 3, 8, 1) and str(r) == "least 8, most 8 ticks (1 way)"
    assert span(p, 1, 3).most == 7 and span(p, 2, 3).most == 3


def test_a_counted_loop_is_walked_its_true_number_of_times():
    p = prog(" set x, 5\nloop:\n nop [1]\n jmp x-- loop\n nop\n")
    r = span(p, 0, 3)
    assert (r.least, r.most, r.ways) == (1 + 6 * 3, 19, 1)             # six times round: x = 5, 4, 3, 2, 1, 0
    q = prog(" set y, 2\n mov x, y\nloop:\n jmp x-- loop\n nop\n")       # the count copied from the other register
    assert span(q, 0, 3).most == 2 + 3


def test_a_jump_on_something_unknown_is_taken_both_ways():
    p = prog(" jmp pin skip\n nop [4]\nskip:\n nop\n")
    r = span(p, 0, 2)
    assert (r.least, r.most, r.ways, r.times) == (1, 6, 2, {1, 6})
    q = prog(" jmp !osre far\n nop\nfar:\n jmp x!=y end [1]\n nop [7]\nend:\n nop\n")
    assert span(q, 0, 4).times == {3, 4, 11, 12}


def test_a_loop_it_cannot_count_is_said_and_not_guessed():
    p = prog(" out x, 8\nloop:\n jmp x-- loop\n nop\n")                  # the count comes from data
    r = span(p, 0, 2)
    assert r.ways == 1 and r.least == 2 and r.most is None and r.loops == {1}
    assert "not bounded" in str(r)
    assert span(p, 0, 2, x=None).most is None and span(prog(" jmp x-- 0\n nop\n"), 0, 1, x=3).most == 4


def test_an_instruction_that_may_wait_ends_a_way_or_is_named():
    p = prog(" jmp pin on\n wait 1 pin 0\non:\n pull block\n nop\n")
    r = span(p, 0, 3)
    assert (r.ways, r.left) == (0, 2) and str(r) == "no way there"
    r = span(p, 0, 3, stop_at_waits=False)
    assert (r.least, r.most, r.ways, r.waits) == (2, 3, 2, {1, 2})
    assert "may wait at [1, 2]" in str(r)
    q = prog(" in pins, 8\n out pins, 1\n nop\n")
    assert span(q, 0, 2).ways == 1 and span(q, 0, 2, autopush=True).ways == 1          # (the first instruction is the start)
    assert span(q, 0, 2, autopull=True).ways == 0 and span(q, 0, 2, autopull=True, stop_at_waits=False).waits == {1}


def test_the_wrap_is_followed_and_a_jump_decided_by_data_refused():
    p = prog(".wrap_target\n nop\n nop [2]\n.wrap\n")
    assert span(p, 1, 0).most == 3 and span(p, 0, 0).most == 4
    for text in (" mov pc, x\n nop\n", " out exec, 16\n nop\n"):
        with pytest.raises(Unsupported):
            span(prog(text), 0, 1)


@pytest.mark.parametrize("seed", range(40))
def test_random_programs_take_in_the_model_what_the_walk_says(seed):
    """Programs of counted loops, delays and jumps on a pin: every time the
    model takes from the first instruction to the last is one of the times
    the walk found, and with a single way it is that one."""
    r = random.Random(seed)
    lines, n = [], 0
    for _ in range(r.randrange(2, 5)):
        kind = r.random()
        if kind < 0.4 and n < 20:
            reg = r.choice("xy")
            lines += [" set %s, %d" % (reg, r.randrange(4)), "l%d:" % n, " nop [%d]" % r.randrange(3),
                      " jmp %s-- l%d [%d]" % (reg, n, r.randrange(2))]
            n += 3
        elif kind < 0.7 and n < 22:
            lines += [" jmp pin s%d [%d]" % (n, r.randrange(3)), " nop [%d]" % r.randrange(4), "s%d:" % n, " nop"]
            n += 3
        else:
            lines += [" set pins, %d [%d]" % (r.randrange(2), r.randrange(5))]
            n += 1
    p = prog("\n".join(lines) + "\n irq set 0\n")
    last = len(p.instructions) - 1
    want = span(p, 0, last)
    assert want.ways and want.most is not None
    b = Bench()
    rec = Recorder(b.model)
    b.host.load_program(p, 0)
    c = SMConfig.for_program(p)
    div = r.choice([1, 2, 3])
    c.set_clkdiv_int_frac(div).set_jmp_pin(3)
    b.host.sm_init(0, c)
    b.host.set_enabled(1)
    for _ in range(600):
        b.pads_in = r.getrandbits(16)
        b.run(1)
    got = measured(rec.log, 0, 0, last)
    assert len(got) > 3 and all(g % div == 0 for g in got)
    assert {g // div for g in got} <= want.times
    if want.ways == 1:
        assert {g // div for g in got} == want.times


# ------------------------------------------------------------------- USB
IN, HS, DATA = USB["usb_in"], USB["usb_hs"], USB["usb_data"]
AFTER_IN = IN.labels["bits"] + 2            # the instruction after the loop that looks for the end of the packet
AFTER_DATA = DATA.labels["payload"] + 2


def test_the_usb_answers_have_no_way_round():
    """What lies between the end of the computer's packet and the device's
    first bit, in each of the three programs that have a part in it."""
    assert str(span(IN, AFTER_IN, IN.labels["head"])) == "least 8, most 8 ticks (1 way)"          # a data packet
    assert str(span(IN, AFTER_IN, 31)) == "least 4, most 4 ticks (1 way)"                          # nothing to send: IRQ 0
    assert span(IN, IN.labels["bits"], IN.labels["bits"]).times == {2}                             # it looks every 2 ticks
    r = span(DATA, AFTER_DATA, AFTER_DATA + 2, stop_at_waits=False)                                 # CRC good: IRQ 0
    assert (r.least, r.most, r.ways) == (2, 2, 1)
    assert span(DATA, DATA.labels["payload"], DATA.labels["payload"]).times == {2}
    r = span(HS, 0, HS.labels["bits"])                                                              # the handshake
    assert (r.least, r.most, r.ways) == (12, 13, 3)


def test_in_the_demonstration_the_model_takes_exactly_those_times():
    spec = importlib.util.spec_from_file_location("demos_for_paths", EXAMPLES / "demos.py")
    demos = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(demos)
    made, init = [], simmod.Sim.__init__

    def recording(self, *a, **k):
        init(self, *a, **k)
        made.append(Recorder(self.model))
    simmod.Sim.__init__ = recording
    try:
        sim, _, _ = demos.usb(lambda *a: None)
    finally:
        simmod.Sim.__init__ = init
    log, div = made[0].log, [m.div_int for m in sim.model.sm]
    data = measured(log, 2, AFTER_IN, IN.labels["head"])
    hs = measured(log, 3, 0, HS.labels["bits"])
    assert len(data) > 10 and set(data) == {8 * div[2]}
    assert len(hs) > 10 and set(hs) == {12 * div[3], 13 * div[3]}


def _line(off, lead):
    line = tu.usb_ls.Line(BIT * (1 + off), tu.DP, tu.DM)
    line.t, line.wave = float(lead), [(0, 1)] * lead       # the host's bits begin `lead` clocks into the chip's
    return line.idle(8)


def _answer(kind, off, lead):
    """Bit times from the end of the host's packet to the device's first edge."""
    line = _line(off, lead)
    if kind == "ack":
        line.send(tu.usb_ls.token("SETUP", tu.ADDR, tu.ENDP)).idle(3)
        line.send(tu.usb_ls.data("DATA0", tu.REQUEST))
    else:
        line.send(tu.usb_ls.token("IN", tu.ADDR, tu.ENDP))
    end = len(line.wave) - round(BIT * (1 + off))
    line.idle(140)
    bus = tu.Bus(line)
    if kind == "data":
        tu.queue_data(bus, "DATA1", tu.DESCRIPTOR)
    (edge, _), = bus.run().answers()
    return (edge - end) / BIT


# What the programs do not fix, at its worst and at its best, in clocks: the
# end of the packet is noticed up to one look (2 ticks) and the input
# synchroniser late; IRQ flag 0 is seen by the handshake machine at its next
# tick; a pad changes in the clock after its instruction.
TICK_RX, TICK_HS, SYNC, PAD, SE0 = 8, 4, 3, 1, 2 * BIT
NOTICE = (0, SYNC + 2 * TICK_RX)
WINDOW = {
    "data": [(n + (1 + 8) * TICK_RX + PAD - SE0) / BIT for n in NOTICE],
    "ack": [(NOTICE[0] + (1 + 2) * TICK_RX + 1 + 12 * TICK_HS + PAD - SE0) / BIT,
            (NOTICE[1] + (1 + 2) * TICK_RX + 1 + TICK_HS + 13 * TICK_HS + PAD - SE0) / BIT],
    "nak": [(NOTICE[0] + (1 + 4) * TICK_RX + 1 + 12 * TICK_HS + PAD - SE0) / BIT,
            (NOTICE[1] + (1 + 4) * TICK_RX + 1 + TICK_HS + 13 * TICK_HS + PAD - SE0) / BIT],
}


def test_the_latest_answer_the_programs_allow_is_inside_what_usb_allows():
    assert WINDOW == {"data": [41 / 16, 60 / 16], "ack": [42 / 16, 69 / 16], "nak": [58 / 16, 85 / 16]}     # 2.6 to 5.3
    assert all(2.0 <= lo and hi <= 6.5 for lo, hi in WINDOW.values())


@pytest.mark.parametrize("kind", ["data", "ack", "nak"])
def test_at_every_phase_and_clock_rate_the_answer_is_inside_its_window(kind):
    """Sixteen phases of the host's bits against the chip's clock, with the
    host's clock 1.5% slow, exact and 1.5% fast (what USB allows)."""
    lo, hi = WINDOW[kind]
    got = [_answer(kind, off, lead) for off in (-0.015, 0.0, 0.015) for lead in range(16)]
    assert lo <= min(got) and max(got) <= hi, (min(got), max(got))
    assert hi - max(got) < 1.5                      # and the window is not far wider than what happens
