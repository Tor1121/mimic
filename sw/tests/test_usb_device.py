"""Towards a low-speed USB device (model only so far, docs/usb-notes.md).
Here: a machine that recognises the tokens addressed to this device, a
machine that receives the data packet after one, and a machine that sends
the handshake, against a host whose clock is a little off the chip's."""
import pytest

import usb_ls
from mimic import regs as R
from mimic.asm import assemble
from util import Bench, start

DP, DM = 2, 3
ADDR, ENDP = 0x5A, 0
BIT = 16                    # chip clocks per bit time, nominally

# Machine 0. No autopush: the ISR is a window on the last 32 bits, and a
# token is exactly 32 bits, so at the end of every packet the ISR either is
# one of the two tokens this device answers or it is not. Y: SETUP to this
# address; OSR: OUT to this address (never shifted). JMP_PIN: pin 27, "the
# line is driven". Two ticks a bit, edge-locked.
USB_TOKEN = """
.program usb_token
.wrap_target
start:
    wait 1 pin 0            ; a packet begins; a quarter of a bit in
bits:
    in pins, 1              ; three quarters into each bit
    jmp pin bits            ; until both lines are low
    mov x, isr
    jmp x!=y second
mine:
    mov isr, x
    push noblock            ; the token itself, for the host
    irq set 2               ; arm the data machine
    jmp start
second:
    mov isr, y              ; try the other constant, then put Y back
    mov y, osr
    jmp x!=y other
    mov y, isr
    jmp mine
other:
    mov y, isr
.wrap
"""

# Machine 1. Armed by IRQ flag 2, it takes the next packet as data: sync and
# identifier, then payload and CRC16 through the CRC unit, autopush at 32.
# SET pins: the CRC controls. JMP_PIN: pin 27. The stall watchdog (vector
# `start`, 16 ticks) is the "else" of both waits that can fail: no data
# packet after the token, and CRC not right.
USB_DATA = """
.program usb_data
.wrap_target
public start:
    set pins, 0             ; CRC off
    mov isr, null
    set x, 14
    wait 1 irq 2            ; a token for this device went by
    wait 1 pin 0            ; its data packet begins
head:
    in pins, 1              ; sync and identifier: fifteen bits ...
    jmp x-- head
    in pins, 1              ; ... and the sixteenth
    set pins, 0b101         ; CRC16 on (set B)
payload:
    in pins, 1
    jmp pin payload         ; until both lines are low
    wait 1 gpio 24          ; CRC_OK, or the watchdog
    irq set 0               ; ask the handshake machine for an ACK
    push                    ; an end mark after the words of a good packet
.wrap
"""

USB_HS = """
.program usb_hs
.side_set 1 opt
.wrap_target
    wait 1 irq 0     side 0 ; an answer is wanted
    mov osr, y
    jmp pin nak
    jmp go
nak:
    out null, 16
    irq clear 1
go:
    set x, 15
    set pindirs, 3   side 1 ; drive the pair (its latches hold the idle level); sending on
bits:
    out pins, 1             ; coded: sync and identifier
    jmp x-- bits
    set pins, 0      side 0 [3] ; both low for two bit times
    set pins, 2      [1]    ; idle for one
    set pindirs, 0
.wrap
"""


def word(bits):
    return sum(b << k for k, b in enumerate(bits))


def token_word(name, addr=ADDR, endp=ENDP):
    """A whole token, sync included, as it sits in the ISR after 32 right shifts."""
    return word(usb_ls.SYNC + usb_ls.token(name, addr, endp))


def load(b, sm, reg, value):
    """Put a 32-bit constant into X or Y: through the TX FIFO and two executed instructions."""
    def ex(text):
        b.host.sm_exec(sm, assemble(".program t\n " + text)["t"].instructions[0])
    b.host.put(sm, value)
    ex("pull")
    ex(f"mov {reg}, osr")


class Bus:
    """The host's line and the device's pads on one pair of wires."""

    def __init__(self, line):
        self.line, self.i, self.seen = line, -1, []
        self.b = Bench(pads=self.pads)
        m = self.b.model
        m.experimental = True
        m.cod_pair = DP
        self.b.host.crc_config(1, 16, 0x8005, residue=0x800D, init_ones=True, send_inverted=True)
        start(self.b, USB_TOKEN, sm=0, in_pins=(DP,), jmp_pin=(27,), in_shift=(True, False, 32),
              clkdiv_int_frac=(8,), edgesync=(), coder=(), enable=False)
        load(self.b, 0, "y", token_word("SETUP"))
        self.b.host.put(0, token_word("OUT"))
        self.b.host.sm_exec(0, assemble(".program t\n pull")["t"].instructions[0])
        prog = assemble(USB_DATA)["usb_data"]
        start(self.b, prog, sm=1, set_pins=(R.VPIN_CRC_LSB, 3), in_pins=(DP,), jmp_pin=(27,),
              in_shift=(True, True, 32), fifo_join=("rx",), clkdiv_int_frac=(8,),
              edgesync=(), coder=(), crc=(), watchdog=(prog.public["start"], 4), enable=False)
        start(self.b, USB_HS, sm=3, out_pins=(DP, 2), set_pins=(DP, 2), sideset_pins=(27,), jmp_pin=(17,),
              out_shift=(True, False, 32), clkdiv_int_frac=(8,), coder=(), enable=False)
        ack = word(usb_ls.SYNC + usb_ls.handshake("ACK"))
        nak = word(usb_ls.SYNC + usb_ls.handshake("NAK"))
        load(self.b, 3, "y", ack | (nak << 16))
        self.b.host.sm_set_pins(3, 2 << DP, 3 << DP)             # the pair's latches: idle (D- high)
        self.i, self.seen = -1, []
        self.b.host.set_enabled(0b1011)

    def pads(self):
        self.i += 1
        p, m = self.line.wave[self.i] if 0 <= self.i < len(self.line.wave) else (0, 1)
        model = self.b.model if hasattr(self, "b") else None
        driven = 0
        if model is not None:
            oe, out = model.pads_oe, model.pads_out
            if (oe >> DP) & 1:
                p, driven = (out >> DP) & 1, 1
            if (oe >> DM) & 1:
                m, driven = (out >> DM) & 1, 1
        self.seen.append((p, m, driven))
        return (p << DP) | (m << DM)

    def run(self, extra=40 * BIT):
        while self.i < len(self.line.wave) + extra:
            self.b.run(8)
        return self

    def rx_words(self, sm):
        out = []
        while not self.b.host.rx_empty(sm):
            out.append(self.b.host.get(sm))
        return out

    def answers(self):
        """What the device drove: a list of (first clock, [(D+, D-) per bit time])."""
        out, k = [], 0
        while k < len(self.seen):
            if self.seen[k][2]:
                first = k
                while k < len(self.seen) and self.seen[k][2]:
                    k += 1
                # the device's own bit time is exactly BIT clocks
                edge = next(i for i in range(first, k) if self.seen[i][0])        # the first sync bit: D+ high
                syms = [self.seen[i][:2] for i in range(edge + BIT // 2, k, BIT)]
                out.append((edge, syms))
            k += 1
        return out


def setup_then_data(off, payload, token=("SETUP", ADDR, ENDP), data="DATA0", gap=3, damage=None):
    line = usb_ls.Line(BIT * (1 + off), DP, DM).idle(8)
    line.send(usb_ls.token(*token)).idle(gap)
    packet = usb_ls.data(data, payload)
    if damage is not None:
        packet[damage] ^= 1
    line.send(packet)
    end_of_host = len(line.wave) - round(BIT * (1 + off))        # where the lines go back to idle
    line.idle(30)
    return line, packet, end_of_host


REQUEST = [0x80, 0x06, 0x00, 0x01, 0x00, 0x00, 0x12, 0x00]       # GET_DESCRIPTOR(device)


@pytest.mark.parametrize("off", [-0.0025, 0.0, 0.0025, 0.01])
@pytest.mark.parametrize("payload", [REQUEST, [0xFF, 0xFF, 0xFF, 0xFF, 0x7E, 0xFD, 0x00, 0xFF]])
def test_a_setup_and_its_data_are_received_and_acknowledged_in_time(payload, off):
    line, packet, end_of_host = setup_then_data(off, payload)
    bus = Bus(line).run()
    assert bus.rx_words(0) == [token_word("SETUP")]              # the token, so the host knows which kind
    words = bus.rx_words(1)
    assert len(words) == 4 and words[3] == 0                     # three words of packet, then the end mark
    got = [(w >> k) & 1 for w in words[:3] for k in range(32)]
    assert got == usb_ls.SYNC + packet                           # stuff bits gone, CRC included
    (edge, syms), = bus.answers()
    assert syms == usb_ls.symbols(usb_ls.handshake("ACK"))       # sync, ACK, both low twice, idle
    assert 2.0 <= (edge - end_of_host) / BIT <= 6.5              # the answer starts inside the allowed window
    assert bus.b.model.irq & 0x07 == 0 and bus.b.model.vpin_out == 0


def test_an_out_token_with_an_empty_data_packet():
    line, packet, _ = setup_then_data(0.0, [], token=("OUT", ADDR, ENDP), data="DATA1")
    bus = Bus(line).run()
    assert bus.rx_words(0) == [token_word("OUT")]
    words = bus.rx_words(1)
    assert len(words) == 2 and words[1] == 0
    assert [(words[0] >> k) & 1 for k in range(32)] == usb_ls.SYNC + packet
    assert [s for _, s in bus.answers()] == [usb_ls.symbols(usb_ls.handshake("ACK"))]
    assert bus.b.model.sm[0].y == token_word("SETUP")            # the constants are back where they were


@pytest.mark.parametrize("token", [("SETUP", ADDR ^ 1, ENDP), ("SETUP", ADDR, 1), ("IN", ADDR, ENDP)])
def test_a_token_for_somebody_else_is_left_alone(token):
    line, _, _ = setup_then_data(0.0, REQUEST, token=token)
    bus = Bus(line).run()
    assert bus.rx_words(0) == [] and bus.rx_words(1) == [] and bus.answers() == []
    assert bus.b.model.sm[0].y == token_word("SETUP")


@pytest.mark.parametrize("damage", [8, 40, 71, 72, 87])
def test_a_damaged_data_packet_gets_no_answer(damage):
    line, _, _ = setup_then_data(0.0, REQUEST, damage=damage)
    bus = Bus(line).run()
    assert bus.answers() == []
    assert len(bus.rx_words(1)) == 3                             # its words, but no end mark
    assert bus.b.bus.read(R.FDEBUG) >> R.FDEBUG_WDT_LSB & 0xF == 0b0010      # and the watchdog's flag for the host


def test_requests_one_after_the_other_and_the_host_s_own_handshakes_in_between():
    """A bad request, two good ones, with an ACK from the host (as after an
    IN) squeezed in before the last: every packet ends with both lines low,
    and that is where every machine starts again."""
    line = usb_ls.Line(BIT, DP, DM).idle(8)
    bad = usb_ls.data("DATA0", REQUEST)
    bad[30] ^= 1
    line.send(usb_ls.token("SETUP", ADDR, ENDP)).idle(3).send(bad).idle(24)
    line.send(usb_ls.token("SETUP", ADDR, ENDP)).idle(3).send(usb_ls.data("DATA0", REQUEST)).idle(24)
    line.send(usb_ls.handshake("ACK")).idle(3)
    line.send(usb_ls.token("SETUP", ADDR, ENDP)).idle(3).send(usb_ls.data("DATA0", REQUEST[::-1])).idle(24)
    bus = Bus(line)
    marks = 0
    while bus.i < len(line.wave) + 20 * BIT:
        bus.b.run(8)
        if bus.b.model.sm[1].pc <= 3:                           # between packets the host empties the FIFO
            marks += len(bus.rx_words(1)) == 4
    assert [s for _, s in bus.answers()] == [usb_ls.symbols(usb_ls.handshake("ACK"))] * 2
    assert marks == 2 and bus.rx_words(0) == [token_word("SETUP")] * 3
