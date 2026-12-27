"""FIFO links (SMx_EXTCTRL.TXLINK): the RX FIFO of one machine feeds the TX
FIFO of the next, with no host in the path."""
import pathlib

import pytest

from mimic import regs as R
from mimic.asm import assemble

from test_model_programs import setup_uart_rx
from util import EXAMPLES, Bench, decode_uart, drive, official, pulses, start

BRIDGE = assemble((pathlib.Path(EXAMPLES) / "bridge.pio").read_text())

# counts down from 0: 0, 0xFFFFFFFF, 0xFFFFFFFE, ...
SOURCE = """
.program source
.wrap_target
    mov isr, x
    push
    jmp x-- again
again:
.wrap
"""
# passes every word on, from its TX FIFO to its RX FIFO
STAGE = """
.program stage
.wrap_target
    pull
    mov isr, osr
    push
.wrap
"""


def counting(n, first=0):
    return [(first - k) & 0xFFFFFFFF for k in range(n)]


def test_words_cross_in_order_and_nothing_is_lost_under_back_pressure():
    b = Bench()
    start(b, SOURCE, sm=0, enable=False)
    start(b, STAGE, sm=1, enable=False, tx_link=())
    b.host.set_enabled(0b11)
    b.run(200)                                   # nobody reads: everything fills up and stops
    assert b.host.tx_level(1) == 4 and b.host.rx_level(1) == 4 and b.host.rx_level(0) == 4
    assert b.model.last[0].stalled and b.model.last[1].stalled
    got = []
    for _ in range(400):                         # now the host reads as fast as it can
        if not b.host.rx_empty(1):
            got.append(b.host.get(1))
        else:
            b.run(1)
    assert len(got) > 60
    assert got == counting(len(got))


def test_without_the_link_bit_nothing_moves():
    b = Bench()
    start(b, SOURCE, sm=0, enable=False)
    start(b, STAGE, sm=1, enable=False)
    b.host.set_enabled(0b11)
    b.run(100)
    assert b.host.rx_level(0) == 4 and b.host.tx_level(1) == 0 and b.host.rx_level(1) == 0


def test_a_word_a_clock():
    """The link itself is not the bottleneck: a stage that only pulls takes a
    word from the source every time the source has one."""
    b = Bench()
    start(b, ".program src\n.wrap_target\n in x, 32\n.wrap", sm=0, enable=False, in_shift=(False, True, 32))
    start(b, ".program sink\n.wrap_target\n out y, 32\n.wrap", sm=1, enable=False,
          out_shift=(True, True, 32), tx_link=())
    b.host.set_enabled(0b11)
    b.run(200)
    moves = sum(1 for _ in range(100) if (b.run(1), 1 in b.model.linked)[1])
    assert moves == 100                          # a push, a move and a pull every clock
    assert b.host.rx_level(0) <= 1 and b.host.tx_level(1) <= 1


def test_it_is_a_chain_and_machine_0_is_its_first_link():
    """Machine 0 has no machine before it: its TXLINK bit does nothing, and
    what machine 3 receives stays in machine 3's RX FIFO."""
    b = Bench()
    start(b, SOURCE, sm=3, enable=False)
    start(b, STAGE, sm=0, enable=False, tx_link=())
    b.host.set_enabled(0b1001)
    b.run(60)
    assert b.host.rx_empty(0) and b.host.tx_empty(0) and not b.model.linked
    assert [b.host.get(3) for _ in range(4)] == counting(4)


def test_four_machines_in_a_row():
    b = Bench()
    start(b, SOURCE, sm=0, enable=False)
    for sm in (1, 2, 3):
        start(b, STAGE, sm=sm, enable=False, tx_link=())
    b.host.set_enabled(0b1111)
    b.run(120)
    assert [b.host.get(3) for _ in range(4)] == counting(4)


def test_the_host_keeps_its_access():
    """A host write to a linked TX FIFO lands, in the clock it is made, and
    the word the link would have moved in that clock moves in the next; a
    host read of the linked RX FIFO takes the word instead of the link."""
    b = Bench()
    start(b, SOURCE, sm=0, enable=False)
    start(b, STAGE, sm=1, enable=False, tx_link=())
    b.host.set_enabled(0b11)
    b.run(40)                                    # nobody reads RX1: everything is full
    b.host.get(1)                                # one word out at the far end ...
    while b.model.fifo[1].tx_full or b.model.fifo[0].rx_empty:
        b.run(1)                                 # ... until the link has a word to move and room for it
    b.bus.write(R.sm_reg(1, R.SM_TXF), 0xDEADBEEF)          # the host takes that room, this clock
    assert 1 not in b.model.linked and b.model.fifo[1].tx[-1] == 0xDEADBEEF
    stolen = b.host.get(0)                       # and takes a word off the source as well
    got = []
    for _ in range(300):
        if not b.host.rx_empty(1):
            got.append(b.host.get(1))
        else:
            b.run(1)
    assert got.count(0xDEADBEEF) == 1
    rest = [w for w in got if w != 0xDEADBEEF]
    seq = counting(len(rest) + 2)[1:]            # the first word was read before
    seq.remove(stolen)                           # every other word once, in order
    assert rest == seq
    assert b.bus.read(R.FDEBUG) & (0xF << R.FDEBUG_TXOVER_LSB | 0xF << R.FDEBUG_RXUNDER_LSB) == 0


def test_joined_fifos_link_too():
    b = Bench()
    start(b, SOURCE, sm=0, enable=False, fifo_join=("rx",))
    start(b, STAGE, sm=1, enable=False, fifo_join=("tx",), tx_link=())
    b.host.set_enabled(0b01)
    b.run(80)
    assert b.host.rx_level(0) == 8 and b.host.tx_level(1) == 8
    b.host.sm_clear_fifos(1)                     # flushing the destination loses only its own words
    b.run(20)
    assert b.host.tx_level(1) == 8
    first = b.model.fifo[1].tx[0]
    assert list(b.model.fifo[1].tx) == counting(8, first)


def line_player(line, pin):
    """Pad input that idles high until the bench's `playing` is set, then
    plays `line` on `pin`, one sample a clock."""
    state = {"t": 0, "bench": None}

    def pads():
        b = state["bench"]
        if b is None or not getattr(b, "playing", False):
            return 1 << pin
        state["t"] += 1
        return (line[state["t"]] if state["t"] < len(line) else 1) << pin
    pads.state = state
    return pads


def uart_line(data, cycles_per_bit, lead=40):
    wave = [1] * lead
    for byte in data:
        for bit in [0] + [(byte >> i) & 1 for i in range(8)] + [1, 1]:
            wave += [bit] * cycles_per_bit
    return wave


def test_uart_relay_changes_the_baud_rate():
    """A UART receiver and a UART transmitter with different dividers: bytes
    arriving at one rate leave at another, and the host does nothing."""
    RX, TX = 3, 4
    data = [0x00, 0xFF, 0x4D, 0x69, 0x6D, 0x69, 0x63, 0xA5]
    line = uart_line(data, 8 * 3)
    player = line_player(line, RX)
    b = Bench(pads=player)
    player.state["bench"] = b
    setup_uart_rx_on(b, 0, RX, div=3)
    prog = BRIDGE["uart_tx_top"]
    start(b, prog, sm=1, enable=False, out_shift=(True, False, 32), out_pins=(TX, 1),
          sideset_pins=(TX,), clkdiv_int_frac=(2,), tx_link=())
    drive(b, 1, {TX: 1})
    b.host.set_enabled(0b11)
    setup = len(b.out)
    b.playing = True
    b.run(len(line) + 400)
    assert decode_uart(b.wave(TX)[setup:], 8 * 2) == data
    assert b.model.irq == 0


def setup_uart_rx_on(b, sm, pin, div):
    import test_model_programs as t
    old = t.RX_PIN
    t.RX_PIN = pin
    try:
        setup_uart_rx(b, sm=sm, div=div)
    finally:
        t.RX_PIN = old
    b.host.enable_in_sync(1 << pin)


@pytest.mark.usefixtures("pico_timing")
def test_serial_to_led_strip_through_three_machines():
    """UART in, WS2812 out: a receiver, a machine that packs three bytes into
    a pixel, and the official ws2812.pio, linked in a row. After set-up the
    host is not involved."""
    RX, LED = 3, 6
    pixels = [0x00FF00, 0x123456, 0xA5C3E1, 0xFFFFFF]
    data = [(p >> s) & 0xFF for p in pixels for s in (16, 8, 0)]
    line = uart_line(data, 8 * 2)
    player = line_player(line, RX)
    b = Bench(pads=player)
    player.state["bench"] = b
    setup_uart_rx_on(b, 0, RX, div=2)
    start(b, BRIDGE["pack3"], sm=1, enable=False, out_shift=(True, False, 32),
          in_shift=(False, False, 32), tx_link=())
    ws = start(b, official("ws2812/ws2812.pio", "ws2812"), sm=2, enable=False,
               sideset_pins=(LED,), out_shift=(False, True, 24), clkdiv_int_frac=(2,), tx_link=())
    drive(b, 2, {LED: 0})
    b.host.set_enabled(0b111)
    b.playing = True
    b.run(len(line) + 600)
    t1, t2, t3 = (ws.public[k] for k in ("T1", "T2", "T3"))
    widths = pulses(b.wave(LED))
    assert set(widths) <= {2 * t1, 2 * (t1 + t2)}
    bits = [int(w == 2 * (t1 + t2)) for w in widths]
    words = [int("".join(map(str, bits[i:i + 24])), 2) for i in range(0, len(bits), 24)]
    assert words == pixels
