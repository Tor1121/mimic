"""One state machine given another program while the other three go on.

Each machine has its own 32 instructions, so loading one does not touch the
memory another is running from, and a host can change what one pin does
without stopping the rest. Here the host is behind the SPI port, where
every access takes a few hundred clocks, so the others really are running
all the while."""
from mimic.asm import assemble_one
from mimic.host import SMConfig
from mimic.sim import Sim

from util import EXAMPLES, decode_uart

SQUARE = assemble_one((EXAMPLES / "square.pio").read_text())
UART = assemble_one((EXAMPLES / "uart_tx.pio").read_text())
SLOW = assemble_one(".program slow\n set pindirs, 1\n.wrap_target\n set pins, 1 [6]\n set pins, 0 [6]\n.wrap\n")
BIT = 16                                         # clocks to a UART bit: 8 ticks of 2 clocks
TEXT = b"all the while"


def bench(change):
    """Machine 0: a square wave on pad 8, a period of 6 clocks. Machine 2:
    a UART on pad 10, sending TEXT. Machine 3: a square wave on pad 11,
    three times slower. Machine 1 on pad 9: a square wave at first; with
    `change`, the host stops it in the middle of all that, loads the UART
    program into it and has it send two bytes."""
    sim = Sim(spi=True)
    h = sim.host
    for sm, prog, pad, div in ((0, SQUARE, 8, 3), (1, SQUARE, 9, 5), (3, SLOW, 11, 1)):
        h.load_program(prog, sm)
        h.sm_init(sm, SMConfig.for_program(prog).set_set_pins(pad, 1).set_clkdiv(div))
    h.load_program(UART, 2)
    uart = SMConfig.for_program(UART).set_out_pins(10, 1).set_sideset_pins(10).set_out_shift(True, False, 32).set_clkdiv(BIT / 8)
    h.sm_set_pins(2, 1 << 10, 1 << 10)
    h.sm_set_pindirs(2, 1 << 10, 1 << 10)
    h.sm_init(2, uart)
    h.set_enabled(0b1111)
    sim.run(200)
    t0 = len(sim.out)
    for byte in TEXT[:4]:
        h.put(2, byte)
    mark = fresh = len(sim.out)
    if change:
        h.set_enabled(0b1101)                    # machine 1 alone stops
        h.load_program(UART, 1)                  # 9 words into its memory, over SPI
        again = SMConfig.for_program(UART).set_out_pins(9, 1).set_sideset_pins(9).set_out_shift(True, False, 32).set_clkdiv(BIT / 8)
        h.sm_set_pins(1, 1 << 9, 1 << 9)
        h.sm_init(1, again)
        fresh = len(sim.out)                     # its pad is high and still; from here on it is a UART
        h.set_enabled(0b1111)
        h.put(1, ord("O"))
        h.put(1, ord("K"))
    spent = len(sim.out) - mark
    for byte in TEXT[4:]:
        while h.tx_full(2):
            sim.run(BIT)
        h.put(2, byte)
    sim.run(BIT * 12 * 6)
    return sim, t0, fresh, spent


def test_three_machines_do_not_notice_the_fourth_being_given_another_program():
    sim, t0, fresh, spent = bench(change=True)
    assert spent > 3000                          # the change took thousands of clocks, and the others ran through it
    # the two square waves never missed a clock: every run of equal levels has its length, to the end
    for pad, half in ((8, 3), (11, 7)):
        wave = sim.wave(pad)[t0:]
        runs, n = [], 1
        for a, b in zip(wave, wave[1:]):
            if a == b:
                n += 1
            else:
                runs.append(n)
                n = 1
        assert len(runs) > 500 and set(runs[1:]) == {half}, (pad, sorted(set(runs)))
    # the UART on machine 2 sent every byte whole, the ones in flight during the change among them
    assert bytes(decode_uart(sim.wave(10)[t0:], BIT)) == TEXT
    # and machine 1 does its new work on the pad where it made a square wave before
    assert bytes(decode_uart(sim.wave(9)[fresh:], BIT)) == b"OK"


def test_without_the_change_the_fourth_goes_on_as_it_was():
    """The comparison: the same bench, machine 1 left alone, makes its
    square wave to the end."""
    sim, t0, mark, spent = bench(change=False)
    assert spent == 0
    wave = sim.wave(9)[t0:]
    edges = [i for i in range(1, len(wave)) if wave[i] != wave[i - 1]]
    assert len(edges) > 300 and {b - a for a, b in zip(edges, edges[1:])} == {5}
    assert bytes(decode_uart(sim.wave(10)[t0:], BIT)) == TEXT
