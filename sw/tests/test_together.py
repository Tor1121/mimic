"""Concurrent wire traffic and two smaller, experimental page layouts."""
import pytest

from mimic import isa, peers_can, peers_usb, regs as R
from mimic.asm import assemble, assemble_one
from mimic.drivers.can import CanNode, CanRx, CanTx
from mimic.drivers.dmx import DmxTx
from mimic.drivers.ps2 import Ps2Keyboard
from mimic.drivers.usb_device import _low_speed_programs, token_word
from mimic.host import SMConfig
from mimic.peers import decode_dmx
from mimic.sim import Sim
from test_can import Bus, PROGS, RXD, TXD
from util import EXAMPLES, example, start

HZ = 48_000_000


def uart(sim, sm):
    start(sim, example("uart_tx"), sm, out_pins=(8, 1), sideset_pins=(8,),
          out_shift=(True, False, 32), clkdiv=(48,))  # 125 kbit/s


def check_uart(sim, t):
    line = sim.wave(8)
    first = line.index(0, t)
    assert line[first + 192:first + 3840:384] == [0, 1, 0, 1, 0, 0, 1, 0, 1, 1]  # A5
    return first, first + 3840


@pytest.mark.parametrize("ports", ["uart+spi", "uart+dmx", "spi+dmx", "uart+spi+dmx+ps2"])
def test_parallel_outputs(ports):
    sim = Sim()
    sim.pads_in = 0xffff
    h = sim.host
    if "uart" in ports:
        uart(sim, 0)
    if "spi" in ports:
        start(sim, example("spi_mode0"), 1, out_pins=(9, 1), sideset_pins=(10,),
              in_pins=(6,), out_shift=(False, True, 8), in_shift=(False, True, 8), clkdiv=(96,))
    if "dmx" in ports:
        dmx = DmxTx(h, 2, example("dmx_tx"), 11, HZ)
    if "ps2" in ports:
        keyboard = Ps2Keyboard(h, 3, example("ps2_tx"), 0, 1, HZ)
        h.store_write(0, [0xa5])  # in the four-port run, the store feeds UART
    sim.run(500)
    t = len(sim.out)
    if "dmx" in ports:
        dmx.send([0x56])
        sim.run((105 if "ps2" in ports else 149) * 48)  # PS/2 needs a head start
    if "ps2" in ports:
        keyboard.send(0x1c)
        sim.run(1800)  # first falling clock edge will be inside the other frames
        h.stream_tx(0, 0, 1)
    elif "uart" in ports:
        h.put(0, 0xa5)
    if "spi" in ports:
        h.put(1, 0x69 << 24)
    sim.run(46000 if "ps2" in ports else 12000)

    # Bound each transfer by events on its own wire, then require a common interval.
    windows = []
    if "uart" in ports:
        windows.append(check_uart(sim, t))
    if "spi" in ports:
        sck, data = sim.wave(10), sim.wave(9)
        edges = [i for i in range(t, len(sck)) if sck[i] and not sck[i - 1]]
        assert [data[i] for i in edges] == [0, 1, 1, 0, 1, 0, 0, 1]
        assert h.get(1) == 0xff
        windows.append((edges[0], edges[-1]))
    if "dmx" in ports:
        wave = sim.wave(11)
        assert decode_dmx(wave[t::48]) == [[0, 0x56]]
        slot = wave.index(0, t) + (89 + 12 + 44) * 48  # break, mark, start code
        windows.append((slot, slot + 44 * 48))
    if "ps2" in ports:
        clock, data = sim.line(1), sim.line(0)
        falls = [i for i in range(t, len(clock)) if clock[i - 1] and not clock[i]]
        assert [data[i] for i in falls] == [0, 0, 0, 1, 1, 1, 0, 0, 0, 0, 1]
        windows.append((falls[0], falls[-1]))
    assert max(a for a, b in windows) < min(b for a, b in windows)


def test_can_and_uart():
    peer = peers_can.Node(48)
    bus = Bus(peer)
    sim = bus.sim
    node = CanNode(sim.host, PROGS, TXD, RXD, HZ, 1e6)
    uart(sim, 3)
    sim.run(600)
    t = len(sim.out)
    node.send(0x123, b"\x00\xff")
    node.poll()
    sim.host.put(3, 0xa5)
    sim.run(6000)
    assert node.poll() == [] and node.tx.acked == [True]
    assert peer.heard == [(0x123, b"\x00\xff", False)] and not peer.errors
    first, end = check_uart(sim, t)
    assert first < sim.line(TXD).index(0, t) < end


def pages(host, sm, first, second):
    """Side-set 1 loads the second page. Side-set 0 returns to the first."""
    a, b = [assemble_one(".program trial\n.side_set 1 opt\n" + s) for s in (first, second)]
    host.store_page(0, a)
    host.store_page(1, b)
    host.load_program(a, sm)
    c = SMConfig.for_program(a).set_wrap(0, 31).set_sideset_pins(27)
    c.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    return c


# SM2 follows packets like usb_in. On IN, skip the ACK and send the
# queued reply. Otherwise only send ACK if SM1 accepted the data.
LISTEN = """
    out y, 32
again:
    wait 1 pin 0
    in pins, 1
    wait 0 pin 0
bits:
    in pins, 1
    jmp pin bits
    mov x, isr
    jmp x!=y other
    out null, 16
    out x, 8 side 1
other:
    mov x, status
    jmp !x again
    set x, 15 side 1
"""
REPLY = """
    set pindirs, 3 [1]
bits:
    out pins, 1
    jmp x-- bits
    set pins, 0 [3]
    set pins, 2 [1]
    set pindirs, 0
    out null, 32
    irq clear 6
    irq clear 0 side 0
"""


def usb_reply(payload):
    # CRC-16/USB in software, least significant bit first.
    crc = 0xffff
    for byte in payload:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0xa001 if crc & 1 else 0)
    return bytes([0x80, 0x4b]) + payload + (crc ^ 0xffff).to_bytes(2, "little")


def three_machine_usb(sim, bit, payload):
    h = sim.host
    # Move ACK to flag 6 so MOV STATUS can see it. This trial has no STALL.
    source = (EXAMPLES / "usb_device.pio").read_text()
    progs = _low_speed_programs(assemble(source))
    data = progs["usb_data"].instructions
    ack = isa.encode_irq(False, False, 1)
    assert data.count(ack) == 1
    data[data.index(ack)] = isa.encode_irq(False, False, 6)
    h.coder_config(nrzi=True, stuff=6, idle=0, pair=2)
    h.crc_config(1, 16, 0x8005, residue=0x800D, init_ones=True, send_inverted=True)
    for sm, name in enumerate(("usb_token", "usb_data")):
        p = progs[name]
        h.load_program(p, sm)
        c = SMConfig.for_program(p).set_in_pins(2).set_jmp_pin(R.VPIN_LINE)
        c.set_in_shift(True, sm == 1, 32).set_clkdiv(bit // 2).set_edgesync().set_coder()
        if sm == 1:
            c.set_sideset_pins(R.VPIN_CRC_LSB).set_mov_status(False, 1).set_tx_link()
            c.set_crc().set_watchdog(p.public["idle"], 4)
        h.sm_init(sm, c)
    h.put(0, token_word("SETUP", 0))
    h.put(0, token_word("OUT", 0))
    h.sm_exec(0, isa.encode_pull())
    h.sm_exec(0, isa.encode_mov(isa.MOVD_Y, isa.MOV_OP_NONE, isa.SRC_OSR))
    h.sm_exec(0, isa.encode_pull())
    c = pages(h, 2, LISTEN, REPLY)
    c.set_in_pins(2).set_out_pins(2, 2).set_set_pins(2, 2).set_jmp_pin(R.VPIN_LINE)
    c.set_in_shift(True, False, 32).set_out_shift(True, True, 32)
    c.set_mov_status(False, 0).set_status_irq(6).set_clkdiv(bit // 2).set_edgesync().set_coder()
    h.sm_init(2, c)
    h.sm_set_pins(2, 2 << 2, 3 << 2)
    # On each return to page zero, reload the IN token.
    # Each record begins with ACK. For IN, an 8-bit count and wire bytes follow.
    token = token_word("IN", 0)
    words = [token, 0xd280]
    for reply in (usb_reply(payload), bytes([0x80, 0x5a])):
        record = bytes([0x80, 0xd2, 8 * len(reply) - 1]) + reply
        words.append(token)
        words.extend(int.from_bytes(record[i:i + 4], "little") for i in range(0, len(record), 4))
    words.append(token)
    h.store_write(64, words, wide=True)
    h.stream_tx(2, 64, len(words), wide=True)
    h.enable_in_sync(7)


@pytest.mark.parametrize("bit", [32, 16])
def test_paged_usb(bit):
    sim = Sim()
    sim.pads_in = 1 << 3
    payload = bytes.fromhex("ff 00 55 aa ff ff 5a 11")
    three_machine_usb(sim, bit, payload)
    sim.run(10 * bit)
    delays = []
    for packet, response in [(peers_usb.token("SETUP", 0, 0), None),
                             (peers_usb.data("DATA0", bytes(range(8))), "ACK"),
                             (peers_usb.token("IN", 0, 0), "DATA1"),
                             (peers_usb.token("IN", 0, 0), "NAK")]:
        line = peers_usb.Line(bit).send(packet)
        t = len(sim.out)
        for dp, dm in line.wave:
            sim.pads_in = dp << 2 | dm << 3
            sim.run(1)
        end = len(sim.out) - bit
        sim.run((3 if response is None else 130) * bit)
        driven = [i for i in range(t, len(sim.out)) if sim.oe[i] & 12]
        if response is None:
            assert not driven
            continue
        assert driven and driven[0] >= end
        assert all(sim.oe[i] & 12 == 12 for i in range(driven[0], driven[-1] + 1))
        edge = next(i for i in driven if sim.out[i] & 4)
        symbols = [(sim.out[i] >> 2 & 1, sim.out[i] >> 3 & 1)
                   for i in range(edge + bit // 2, driven[-1] + 1, bit)]
        expected = peers_usb.data(response, payload) if response == "DATA1" else peers_usb.handshake(response)
        assert symbols == peers_usb.symbols(expected)
        delay = (edge - end) / bit
        delays.append(delay)
        if bit == 32:
            assert 2 <= delay <= 6.5
        else:
            assert delay > 6.5
    assert delays == ([5.3125, 4.8125, 4.8125] if bit == 32 else [8.375, 7.875, 7.875])
    assert sim.model.swaps == 6 and sim.host.bus.read(R.CTRL) & 15 == 7
    assert [sim.host.get(1) for _ in range(3)] == [0x03020100, 0x07060504, token_word("SETUP", 0)]


# SM0 loads the sender before it checks for idle. Once driving it
# compares TXD and RXD at tick 6 of each bit, including stuff bits.
ARM = """
    wait 1 irq 7
    out x, 8 side 1
"""
SEND = """
quiet:
    set y, 20
look:
    jmp pin quiet [2]
    jmp y-- look
    jmp pin quiet
    set pindirs, 1
    irq set 6 [6]
bits:
    out pins, 1 [5]
    jmp pin lost
    jmp x-- bits
    set pins, 1 [7]
    out null, 32 [5]
    mov isr, pins
    push
    set pindirs, 0
    set pins, 0 [7]
    irq clear 6 side 0
lost:
    set pindirs, 0
    set pins, 0
    irq set 5
    irq clear 6 side 0
"""


@pytest.mark.parametrize("other", [None, 0x100, 0x700])
def test_paged_can(other):
    peer = peers_can.Node(48)
    bus = Bus(peer, delay=3)
    sim = bus.sim
    h = sim.host
    rx = CanRx(h, 1, PROGS["can_rx"], TXD, RXD, HZ, 1e6)
    h.pin_match({TXD: 1, RXD: 0})
    c = pages(h, 0, ARM, SEND)
    c.set_out_pins(TXD, 1).set_set_pins(TXD, 1).set_in_pins(RXD).set_jmp_pin(R.VPIN_MATCH)
    c.set_out_shift(False, True, 32).set_in_shift(False, False, 32).set_clkdiv(6).set_coder()
    h.sm_init(0, c)
    data = bytes([0xff, 0] * 4)
    words = CanTx.words(0x400, data)
    h.store_write(64, words, wide=True)
    h.stream_tx(0, 64, len(words), wide=True)
    h.set_enabled(1)
    sim.run(600)
    h.bus.write(R.IRQ_FORCE, 1 << 7)
    if other is not None:
        # Queue at our first dominant bit, before the peer samples it.
        for _ in range(800):
            if sim.model.pads_oe & (1 << TXD):
                break
            sim.run(1)
        assert sim.model.pads_oe & (1 << TXD)
        peer.send(other, b"peer")
    received = []
    for _ in range(30):
        sim.run(48 * 10)
        received.extend(rx.frames())
    assert not peer.errors and sim.model.swaps == 2 and h.bus.read(R.CTRL) & 15 == 3
    lost = other == 0x100
    assert bool(h.bus.read(R.IRQ) & (1 << 5)) == lost
    assert peer.heard == ([] if lost else [(0x400, data, False)])
    assert peer.lost == int(other == 0x700)
    if lost:
        assert h.rx_empty(0)
    else:
        assert not h.rx_empty(0) and h.get(0) & 1 == 0
    assert received == ([] if other is None else [(other, b"peer", False)])
    assert peer.acked == ([] if other is None else [True])
    assert rx.bad == 0 and rx.own == int(not lost)

    if lost:
        # Discard the unsent tail. Reuse both stored pages and the original
        # frame after the winning frame has been acknowledged.
        h.sm_init(0, c)
        h.bus.write(R.IRQ, 1 << 5)
        h.stream_tx(0, 64, len(words), wide=True)
        h.set_enabled(1)
        h.bus.write(R.IRQ_FORCE, 1 << 7)
        sim.run(48 * 160)
        assert not peer.errors and peer.heard == [(0x400, data, False)]
        assert not h.rx_empty(0) and h.get(0) & 1 == 0
        assert rx.frames() == [] and rx.bad == 0 and rx.own == 1
        assert sim.model.swaps == 4
