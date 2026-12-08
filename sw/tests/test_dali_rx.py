"""DALI, the lamp's side: dali_rx.pio follows the change in the middle of
every bit and gives up, by the stall watchdog, when one does not come. The controller is modelled here from the
protocol's definition, and is also the chip's own dali.pio."""
import pytest

from mimic.asm import assemble
from mimic.drivers.dali import BAD, DaliRx, DaliTx
from test_modbus import Line
from util import EXAMPLES, Bench

PROGS = dict(assemble((EXAMPLES / "dali.pio").read_text()), **assemble((EXAMPLES / "dali_rx.pio").read_text()))
DIV, HALF = 4, 32                        # four clocks a tick, eight ticks half a bit
PIN = 1
COMMANDS = [(0xFF, 0x00), (0x03, 0xFE), (0xA5, 0x5A), (0x00, 0x90), (0xFE, 0xFF), (0x01, 0x01)]


def command(line, address, data, half=HALF, rest=4.0):
    """A start bit and sixteen bits, most significant first, then the line
    at rest for `rest` bit times."""
    for bit in [1] + [(address >> k) & 1 for k in range(7, -1, -1)] + [(data >> k) & 1 for k in range(7, -1, -1)]:
        line.samples += [1 - bit] * half + [bit] * half
    line.samples += [1] * int(rest * 2 * half)


def lamp():
    line = Line()
    b = Bench(pads=lambda: line.level() << PIN)
    rx = DaliRx(b.host, 0, PROGS["dali_rx"], PIN, DIV)
    line.quiet(10)
    return b, line, rx


def hear(b, line, rx):
    got = []
    while line.left() > 0:
        b.run(64)
        got += rx.poll()
    b.run(400)
    return got + rx.poll()


def test_commands_arrive():
    b, line, rx = lamp()
    for address, data in COMMANDS:
        command(line, address, data)
    assert hear(b, line, rx) == COMMANDS


def test_two_bit_times_of_rest_are_enough():
    b, line, rx = lamp()
    for address, data in COMMANDS:
        command(line, address, data, rest=2.0)               # the least the protocol allows
    assert hear(b, line, rx) == COMMANDS


@pytest.mark.parametrize("half", [29, 30, 31, 33, 34, 35])
def test_the_controller_s_clock_may_be_nine_percent_off(half):
    """DALI allows ten percent; 29 and 35 clocks for a half bit of 32 are
    nine. The program follows the change in the middle of every bit, so the
    error does not add up over the command. (Twelve percent slow fails.)"""
    b, line, rx = lamp()
    for address, data in COMMANDS:
        command(line, address, data, half=half)
    assert hear(b, line, rx) == COMMANDS


def test_a_command_may_begin_at_any_moment():
    """While the line rests the stall watchdog goes round, every 33 ticks
    or so, and sends the program back to its wait. A command that begins
    just then must not be missed: tried for every clock of two rounds."""
    for extra in range(0, 300, 3):
        b, line, rx = lamp()
        line.samples += [1] * extra
        command(line, 0xA5, 0x5A)
        command(line, 0x12, 0x34, rest=2.0)
        assert hear(b, line, rx) == [(0xA5, 0x5A), (0x12, 0x34)], extra


def test_what_is_not_a_command_is_marked():
    b, line, rx = lamp()
    line.samples += [0] * (5 * HALF) + [1] * (40 * HALF)     # the line pulled low for a while
    command(line, 0x12, 0x34)
    assert hear(b, line, rx) == [None, (0x12, 0x34)]
    assert BAD == 0xFFFFFFFF


def test_a_command_cut_short_is_given_up():
    b, line, rx = lamp()
    command(line, 0xA5, 0x5A)
    line.samples = line.samples[:-(8 * HALF + 10 * HALF)] + [1] * (20 * HALF)    # the last five bits never come
    command(line, 0x12, 0x34)
    assert hear(b, line, rx) == [None, (0x12, 0x34)]


def test_a_line_stuck_low_is_one_event_not_a_flood():
    b, line, rx = lamp()
    line.samples += [0] * 20000 + [1] * 2000
    command(line, 0x12, 0x34)
    assert hear(b, line, rx) == [None, (0x12, 0x34)]


def test_a_line_at_rest_says_nothing():
    b, line, rx = lamp()
    b.run(20000)
    assert rx.poll() == []


def test_the_chip_s_own_controller_is_heard():
    a = Bench()
    tx = DaliTx(a.host, 0, PROGS["dali_tx"], 0, DIV)
    a.run(100)
    mark = len(a.out)
    for address, data in COMMANDS:
        tx.send(address, data)
    a.run(len(COMMANDS) * 20 * 64 + 2000)
    b, line, rx = lamp()
    line.samples += a.wave(0)[mark:]
    assert hear(b, line, rx) == COMMANDS
