"""RC5 infrared. Sending: carrier and code from one machine, checked pulse
by pulse and read by sigrok's RC5 decoder. Receiving: what an infrared
receiver module would make of it, from a remote control written here from
the definition, with its clock well off, and from the chip's own sender."""
import pytest

import sigrok
from mimic.asm import assemble
from mimic.drivers.rc5 import Rc5Rx, Rc5Tx
from sigrok import decode
from util import EXAMPLES, Bench, runs

needs_sigrok = pytest.mark.skipif(not sigrok.HAVE, reason="sigrok-cli is not installed")
PROGS = assemble((EXAMPLES / "rc5.pio").read_text())
CLK = 144_000 * 2                       # two clocks a tick of the sender: a carrier period is eight clocks
LED, PIN = 0, 1
COMMANDS = [(5, 0x35), (0, 0), (31, 63), (0x15, 0x2A), (1, 1)]


def bits_of(toggle, address, command):
    word = (0b11 << 12) | (toggle << 11) | (address << 6) | command
    return [(word >> k) & 1 for k in range(13, -1, -1)]


def sent(commands, held=()):
    b = Bench()
    tx = Rc5Tx(b.host, 0, PROGS["rc5_tx"], LED, CLK)
    b.run(40)
    mark = len(b.out)
    for k, (address, command) in enumerate(commands):
        tx.send(address, command, held=k in held)
        b.run(14 * 256 * 2 + 3000)
    return b.wave(LED)[mark:]


def envelope(wave, gap=48):
    """What a receiver module gives: 0 during a burst, 1 when dark. A module
    needs several carrier periods without a pulse before it calls it dark;
    six are taken here (48 clocks). Where one burst follows another the
    sender's pulses are once nine ticks apart instead of four, which a
    module does not notice."""
    out, last = [], None
    ons = [k for k, v in enumerate(wave) if v]
    lit = [0] * len(wave)
    for a, c in zip(ons, ons[1:] + [None]):
        end = c if c is not None and c - a <= gap else a + 2
        for k in range(a, min(end, len(wave))):
            lit[k] = 1
    return [1 - v for v in lit]


def halves(level_runs, half):
    """Stretches of a level, as a list of half bits."""
    out = []
    for v, n in level_runs:
        out += [v] * round(n / half)
    return out


def read(env, half):
    """Commands in a receiver's output, by the definition: a fall in the
    middle of a bit is a 1. (bits, where the first fall is)."""
    out, k, at = [], 0, 0
    rs = runs(env)
    while k < len(rs):
        v, n = rs[k]
        if v == 0:                                           # the burst of the first start bit
            j, hs = k, [1]                                   # ... whose dark first half is the rest before it
            while j < len(rs) and (rs[j][0] == 0 or rs[j][1] < 3 * half):
                hs += [rs[j][0]] * round(rs[j][1] / half)
                j += 1
            hs += [1]
            out.append(([1 if hs[i] == 1 and hs[i + 1] == 0 else 0 for i in range(0, 28, 2)], at))
            at += sum(r[1] for r in rs[k:j])
            k = j
        else:
            at += n
            k += 1
    return out


def test_the_code_on_the_led():
    wave = sent(COMMANDS)
    got = read(envelope(wave), 256)                           # half a bit: 128 ticks of two clocks
    toggles = [1, 0, 1, 0, 1]                                 # a new press each time
    assert [g[0] for g in got] == [bits_of(t, a, c) for t, (a, c) in zip(toggles, COMMANDS)]


def test_the_carrier():
    """Every burst is 32 pulses (64 where two halves meet), each a quarter
    of a carrier period long, a period apart."""
    wave = sent(COMMANDS[:2])
    ons = [k for k in range(1, len(wave)) if wave[k] and not wave[k - 1]]
    widths = {n for v, n in runs(wave) if v}
    assert widths == {2}                                      # one tick of two clocks: a quarter of the period
    bursts, cur = [], [ons[0]]
    for a in ons[1:]:
        if a - cur[-1] == 8:
            cur.append(a)
        else:
            bursts.append(cur)
            cur = [a]
    bursts.append(cur)
    assert {len(x) for x in bursts} <= {32, 64} and 32 in {len(x) for x in bursts}
    assert all(c - a == 8 for x in bursts for a, c in zip(x, x[1:]))


def test_every_bit_is_as_long_as_it_should_be():
    """A bit is 256 ticks to the tick: in a command of nothing but ones the
    bursts begin exactly 512 clocks apart, fourteen of them. And in any
    command, burst or dark, no stretch is more than three ticks from a
    whole number of half bits."""
    wave = sent([(31, 63)])
    ons = [k for k in range(1, len(wave)) if wave[k] and not wave[k - 1]]
    starts = [ons[0]] + [c for a_, c in zip(ons, ons[1:]) if c - a_ > 48]
    assert len(starts) == 14 and {c - a_ for a_, c in zip(starts, starts[1:])} == {512}
    for address, command in COMMANDS:
        env = envelope(sent([(address, command)]))
        inside = runs(env)[1:-1]                              # between the dark before and the dark after
        assert all(abs(n - 256 * round(n / 256)) <= 6 for v, n in inside), inside


def test_a_key_held_keeps_the_toggle_bit():
    got = read(envelope(sent([(5, 9), (5, 9), (5, 9)], held={1})), 256)
    assert [g[0][2] for g in got] == [1, 1, 0]


@needs_sigrok
def test_read_by_sigrok():
    env = envelope(sent(COMMANDS))
    out = decode(env, CLK, "ir_rc5:ir=0", "ir_rc5", channels=1, idle=1, lead=2000)
    text = " / ".join(out)
    for address, command in COMMANDS:
        assert "Address: %d" % address in text and "Command: %d" % command in text, text


# ---- receiving -----------------------------------------------------------------------
def remote(commands, half, rest=20000):
    """The receiver module's output for commands from a remote control whose
    half bit is `half` clocks."""
    out = [1] * 3000
    for toggle, address, command in commands:
        for bit in bits_of(toggle, address, command):
            out += ([1] * half + [0] * half) if bit else ([0] * half + [1] * half)
        out += [1] * rest
    return out


def heard(samples):
    at = [0]

    def level():
        v = samples[at[0]] if at[0] < len(samples) else 1
        at[0] += at[0] < len(samples)
        return v << PIN
    b = Bench(pads=level)
    rx = Rc5Rx(b.host, 0, PROGS["rc5_rx"], PIN, CLK)
    got = []
    while at[0] < len(samples):
        b.run(256)
        got += rx.poll()
    b.run(2000)
    return got + rx.poll()


SEEN = [(1, 5, 0x35), (0, 0, 0), (1, 31, 63), (0, 0x15, 0x2A), (1, 1, 1)]


def test_commands_arrive():
    assert heard(remote(SEEN, 256)) == SEEN


def test_a_command_may_begin_at_any_moment():
    """While the line rests the stall watchdog goes round and sends the
    program back to its wait. A command that begins just then must not be
    missed: tried at every tick of one of its rounds and a little more (a
    round is some 1,100 clocks, a tick 32)."""
    for extra in range(0, 1300, 32):
        assert heard([1] * extra + remote(SEEN[1:2], 256, rest=3000)) == SEEN[1:2], extra


@pytest.mark.parametrize("half", [210, 230, 282, 320])
def test_a_remote_control_whose_clock_is_far_off(half):
    """From 18 percent fast to 25 percent slow (205 clocks, 20 percent fast, fails)."""
    assert heard(remote(SEEN, half)) == SEEN


def test_what_is_not_a_command_is_given_up():
    noise = [1] * 3000 + [0] * 300 + [1] * 30000                  # a flash of light
    assert heard(noise + remote(SEEN[:1], 256)) == [None, SEEN[0]]
    cut = remote(SEEN[:1], 256)[:3000 + 9 * 512] + [1] * 30000    # a command that stops after nine bits
    assert heard(cut + remote(SEEN[1:2], 256)) == [None, SEEN[1]]


def test_a_dark_room_says_nothing():
    assert heard([1] * 200000) == []


def test_the_chip_s_own_sender_is_heard():
    env = envelope(sent(COMMANDS))
    assert heard([1] * 3000 + env) == SEEN
