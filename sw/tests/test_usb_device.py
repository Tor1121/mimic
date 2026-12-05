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
# one of the two tokens this device answers or it is not. The two constants
# (SETUP and OUT to this address) are in Y and OSR; after a miss on Y the two
# change places, so nothing has to be put back. JMP_PIN: pin 27, "the line is
# driven". Two ticks a bit, edge-locked. Its RX FIFO feeds machine 1's TX
# FIFO through the FIFO link.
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
    push noblock            ; the token, to the data machine
    jmp start
second:
    mov isr, y              ; Y and OSR change places
    mov y, osr
    mov osr, isr
    jmp x!=y start
    mov isr, x
    jmp mine
.wrap
"""

# Machine 1 listens to the start of every packet. Fourteen bits in, it looks
# whether machine 0 has handed it a token (its TX FIFO, MOV STATUS); if so
# this packet is the data for it: the rest goes through the CRC unit into the
# RX FIFO, autopush at 32, and a good packet is followed there by its token,
# which ends it and says which kind it was. `wait 1 gpio 24` (CRC_OK) is the
# verdict; the stall watchdog, with the idle wait as its vector, is the
# "else". SET pins: the CRC controls. JMP_PIN: pin 27.
USB_DATA = """
.program usb_data
.wrap_target
public idle:
    wait 1 pin 0            ; a packet begins
    in pins, 1
    set x, 9
    in pins, 1
    set pins, 0             ; CRC off, in case the last packet went wrong
head:
    in pins, 1              ; ten more bits of sync and identifier
    jmp x-- head
    in pins, 1              ; bit 12
    mov x, status           ; zero: machine 0 has handed over a token
    in pins, 1              ; bit 13
    jmp !x mine
skip:
    jmp pin skip            ; not for this device: spin to the end of the packet
    mov isr, null           ; (a WAIT here would be cut short by the watchdog)
    jmp idle
mine:
    in pins, 1              ; bit 14
    pull                    ; take the token
    in pins, 1              ; bit 15, the last of the identifier
    set pins, 0b101         ; CRC16 on (set B)
payload:
    in pins, 1
    jmp pin payload         ; until both lines are low
    wait 1 gpio 24          ; CRC_OK, or the watchdog
    irq set 0               ; ask the handshake machine for an ACK
    mov isr, osr
    push                    ; the token after the data
.wrap
"""

# Machine 2. Like machine 0 it compares the last 32 bits at each end of
# packet, here with the IN token for this address (Y). TX FIFO empty: it asks
# the handshake machine for a NAK. Otherwise it sends the packet in the FIFO:
# first word, low half sync and identifier, high half the payload's bit count
# minus 2 (0 for an empty packet); then the payload. Autopull moves the first
# word into the OSR as soon as it is written, so "a packet is ready" is two
# tests: the OSR is not empty, and the TX FIFO holds the rest (MOV STATUS
# with N set by the host to the number of payload words, before it writes
# the packet). A packet half written over SPI is then never sent. The CRC unit appends
# CRC16. Four ticks a bit, so that there is room between two bits to load the
# count, switch the CRC on and take the empty case. Side-set: the four unit
# controls (CRC_EN, CRC_SEND, CRC_SET); OUT and SET pins: the pair.
# Y is used as a second counter while sending and restored from the ISR,
# which still holds the token.
USB_IN = """
.program usb_in
.side_set 3
.wrap_target
start:
    wait 1 pin 0        side 0 [1]
bits:
    in pins, 1          side 0 [1]      ; five eighths into each bit
    jmp pin bits        side 0 [1]      ; until both lines are low
    mov x, isr          side 0 [1]
    jmp x!=y start      side 0 [1]
    mov x, status       side 0 [1]      ; zero: the rest of a packet is in the TX FIFO ...
    jmp !x rest         side 0 [1]
nak:
    irq set 1           side 0          ; a NAK ...
    irq set 0           side 0          ; ... from the handshake machine
    jmp start           side 0
rest:
    jmp !osre send      side 0 [1]      ; ... and its first word is in the OSR
    jmp nak             side 0
send:
    set pindirs, 3      side 0 [3]      ; drive the pair
    set x, 14           side 0 [1]
head:
    out pins, 1         side 0 [1] ; sync and identifier: fifteen bits ...
    jmp x-- head        side 0 [1]
    out pins, 1         side 0     ; ... and the sixteenth
    out x, 16           side 0b101     ; the count; CRC16 on (set B) for what follows
    jmp !x empty        side 0b101
    set y, 15           side 0b101
payload:
    out pins, 1         side 0b101 [1] ; all but the last payload bit
    jmp x-- payload     side 0b101 [1]
    out pins, 1         side 0b101 [1] ; the last
    jmp crc             side 0b111 [1] ; from here the bits come from the CRC unit
empty:
    set y, 15           side 0b111
crc:
    out pins, 1         side 0b111 [1]
    jmp y-- crc         side 0b111 [1]
    set pins, 0         side 0 [3]      ; both lines low for two bit times
    nop                 side 0 [3]
    set pins, 2         side 0 [3]      ; idle for one
    set pindirs, 0      side 0
    mov y, isr          side 0          ; the token constant back into Y
.wrap
"""

USB_HS = """
.program usb_hs
.wrap_target
    wait 1 irq 0            ; an answer is wanted
    mov osr, y
    jmp pin nak
    jmp go
nak:
    out null, 16
    irq clear 1
go:
    set x, 15
    set pindirs, 3          ; drive the pair (its latches hold the idle level)
bits:
    out pins, 1             ; coded: sync and identifier
    jmp x-- bits
    set pins, 0      [3]    ; both low for two bit times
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
              in_shift=(True, True, 32), clkdiv_int_frac=(8,), tx_link=(), mov_status=(False, 1),
              edgesync=(), coder=(), crc=(), watchdog=(prog.public["idle"], 4), enable=False)
        start(self.b, USB_IN, sm=2, in_pins=(DP,), jmp_pin=(27,), out_pins=(DP, 2), set_pins=(DP, 2),
              sideset_pins=(R.VPIN_CRC_LSB,), in_shift=(True, False, 32), out_shift=(True, True, 32),
              mov_status=(False, 15), clkdiv_int_frac=(4,), edgesync=(), coder=(), crc=(), enable=False)
        load(self.b, 2, "y", token_word("IN"))
        self.b.host.sm_exec(2, assemble(".program t\n out null, 32")["t"].instructions[0])   # OSR empty again
        start(self.b, USB_HS, sm=3, out_pins=(DP, 2), set_pins=(DP, 2), jmp_pin=(17,),
              out_shift=(True, False, 32), clkdiv_int_frac=(8,), coder=(), enable=False)
        ack = word(usb_ls.SYNC + usb_ls.handshake("ACK"))
        nak = word(usb_ls.SYNC + usb_ls.handshake("NAK"))
        load(self.b, 3, "y", ack | (nak << 16))
        self.b.host.sm_set_pins(3, 2 << DP, 3 << DP)             # the pair's latches: idle (D- high)
        self.i, self.seen = -1, []
        self.b.host.set_enabled(0b1111)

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
    words = bus.rx_words(1)
    assert len(words) == 4 and words[3] == token_word("SETUP")   # three words of packet, then its token
    got = [(w >> k) & 1 for w in words[:3] for k in range(32)]
    assert got == usb_ls.SYNC + packet                           # stuff bits gone, CRC included
    (edge, syms), = bus.answers()
    assert syms == usb_ls.symbols(usb_ls.handshake("ACK"))       # sync, ACK, both low twice, idle
    assert 2.0 <= (edge - end_of_host) / BIT <= 6.5              # the answer starts inside the allowed window
    assert bus.b.model.irq & 0x07 == 0 and bus.b.model.vpin_out == 0


def test_an_out_token_with_an_empty_data_packet():
    line, packet, _ = setup_then_data(0.0, [], token=("OUT", ADDR, ENDP), data="DATA1")
    bus = Bus(line).run()
    words = bus.rx_words(1)
    assert len(words) == 2 and words[1] == token_word("OUT")
    assert [(words[0] >> k) & 1 for k in range(32)] == usb_ls.SYNC + packet
    assert [s for _, s in bus.answers()] == [usb_ls.symbols(usb_ls.handshake("ACK"))]
    m0 = bus.b.model.sm[0]
    assert {m0.y, m0.osr} == {token_word("SETUP"), token_word("OUT")}        # the two constants, in either order


@pytest.mark.parametrize("token", [("SETUP", ADDR ^ 1, ENDP), ("SETUP", ADDR, 1), ("IN", ADDR ^ 0x40, ENDP)])
def test_a_token_for_somebody_else_is_left_alone(token):
    line, _, _ = setup_then_data(0.0, REQUEST, token=token)
    bus = Bus(line).run()
    assert bus.rx_words(0) == [] and bus.rx_words(1) == [] and bus.answers() == []
    m0 = bus.b.model.sm[0]
    assert {m0.y, m0.osr} == {token_word("SETUP"), token_word("OUT")}


@pytest.mark.parametrize("damage", [8, 40, 71, 72, 87])
def test_a_damaged_data_packet_gets_no_answer(damage):
    line, _, _ = setup_then_data(0.0, REQUEST, damage=damage)
    bus = Bus(line).run()
    assert bus.answers() == []
    assert len(bus.rx_words(1)) == 3                             # its words, but no token after them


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
        if bus.b.model.sm[1].pc == 0:                           # between packets the host empties the FIFO
            marks += bus.rx_words(1)[-1:] == [token_word("SETUP")]
    assert [s for _, s in bus.answers()] == [usb_ls.symbols(usb_ls.handshake("ACK"))] * 2
    assert marks == 2


# ---- the IN machine ---------------------------------------------------------
DESCRIPTOR = [0x12, 0x01, 0x10, 0x01, 0x00, 0x00, 0x00, 0x08]   # the first eight bytes of a device descriptor


def queue_data(bus, name, payload, pause=0):
    """What the host library would write to machine 2's TX FIFO for one data packet."""
    bits = [b for byte in payload for b in usb_ls.lsb_first(byte, 8)]
    head = word(usb_ls.SYNC + usb_ls.pid_bits(name))
    words = [word(bits[i:i + 32]) for i in range(0, len(bits), 32)]
    m = bus.b.model.sm[2]                                    # STATUS_N: how many words follow the first
    bus.b.bus.write(R.sm_reg(2, R.SM_EXECCTRL),
                    (m.execctrl & ~(0xF << R.EXECCTRL_STATUS_N_LSB)) | (len(words) << R.EXECCTRL_STATUS_N_LSB))
    bus.b.run(4)
    for w in [head | ((len(bits) - 2 if bits else 0) << 16)] + words:
        bus.b.host.put(2, w)
        bus.b.run(pause)


def in_token(off=0.0, n=1):
    line = usb_ls.Line(BIT * (1 + off), DP, DM).idle(8)
    ends = []
    for _ in range(n):
        line.send(usb_ls.token("IN", ADDR, ENDP))
        ends.append(len(line.wave) - round(BIT * (1 + off)))
        line.idle(140)
    return line, ends


@pytest.mark.parametrize("off", [-0.0025, 0.0, 0.0025])
def test_an_in_with_nothing_to_send_gets_a_nak(off):
    line, (end,) = in_token(off)
    bus = Bus(line).run()
    (edge, syms), = bus.answers()
    assert syms == usb_ls.symbols(usb_ls.handshake("NAK"))
    assert 2.0 <= (edge - end) / BIT <= 6.5
    assert bus.b.model.irq & 3 == 0 and bus.rx_words(1) == []


@pytest.mark.parametrize("off", [-0.0025, 0.0, 0.0025])
@pytest.mark.parametrize("name,payload", [
    ("DATA1", DESCRIPTOR),
    ("DATA0", [0xFF, 0xFF, 0xFF, 0xFE, 0xFF, 0x7F, 0xFF, 0x3F]),         # stuff bits, in the CRC too
    ("DATA1", []),                                                       # the status stage of a request without data
    ("DATA0", [0xA5]),
    ("DATA1", [0x09, 0x02, 0x22, 0x00]),
])
def test_an_in_with_a_packet_queued_sends_it_with_its_crc(name, payload, off):
    line, (end,) = in_token(off)
    bus = Bus(line)
    queue_data(bus, name, payload)
    bus.run()
    (edge, syms), = bus.answers()
    assert syms == usb_ls.symbols(usb_ls.data(name, payload))            # sync, identifier, payload, CRC16, end
    assert 2.0 <= (edge - end) / BIT <= 6.5
    m = bus.b.model
    assert bus.b.host.tx_empty(2) and m.sm[2].y == token_word("IN") and m.vpin_out == 0 and m.pads_oe & 0xC == 0


def test_nak_until_the_host_has_queued_a_packet_then_the_packet_then_nak_again():
    line, ends = in_token(n=4)
    bus = Bus(line)
    while bus.i < len(line.wave):
        bus.b.run(8)
        if ends[1] - 40 * BIT < bus.i <= ends[1] - 40 * BIT + 8:           # some time before the second IN
            queue_data(bus, "DATA1", DESCRIPTOR)
            queue_data_done = True
    kinds = [s for _, s in bus.answers()]
    nak = usb_ls.symbols(usb_ls.handshake("NAK"))
    assert kinds == [nak, usb_ls.symbols(usb_ls.data("DATA1", DESCRIPTOR)), nak, nak]


def test_a_packet_half_written_by_the_host_is_not_sent():
    """The host is slow: between two of its FIFO writes a whole IN goes by.
    The device answers NAK until the last word is in."""
    line, ends = in_token(n=6)
    bus = Bus(line)
    bus.b.run(ends[0] - 30 * BIT)
    queue_data(bus, "DATA1", DESCRIPTOR, pause=150 * BIT)                # three words, an IN between each two
    bus.run()
    kinds = [s for _, s in bus.answers()]
    nak = usb_ls.symbols(usb_ls.handshake("NAK"))
    sent = usb_ls.symbols(usb_ls.data("DATA1", DESCRIPTOR))
    assert sent in kinds and set(map(tuple, kinds)) == {tuple(nak), tuple(sent)}
    assert kinds.count(sent) == 1 and kinds.index(sent) >= 2


def test_a_whole_control_transfer():
    """GET_DESCRIPTOR as a host does it: SETUP and its request; IN, twice
    before the far side of SPI has the answer ready; the answer; the host's
    ACK; and the status stage, an OUT with an empty packet."""
    line = usb_ls.Line(BIT * 1.0025, DP, DM).idle(8)
    line.send(usb_ls.token("SETUP", ADDR, ENDP)).idle(3).send(usb_ls.data("DATA0", REQUEST)).idle(30)
    for _ in range(3):
        line.send(usb_ls.token("IN", ADDR, ENDP)).idle(130)
    third_in_done = len(line.wave)
    line.wave[third_in_done - 20 * BIT:third_in_done] = []          # the host's ACK comes right after the data
    line.t = float(len(line.wave))
    line.send(usb_ls.handshake("ACK")).idle(6)
    line.send(usb_ls.token("OUT", ADDR, ENDP)).idle(3).send(usb_ls.data("DATA1", [])).idle(30)
    bus = Bus(line)
    request = None
    while bus.i < len(line.wave):
        bus.b.run(8)
        # the host on SPI: when the request has arrived (its token is the
        # fourth word), take it, and some time later queue the answer
        if request is None and len(bus.b.model.fifo[1].rx) == 4:
            words = bus.rx_words(1)
            assert words[3] == token_word("SETUP")
            request = [(w >> k) & 1 for w in words[:3] for k in range(32)][16:80]
            ready_at = bus.i + 260 * BIT
        if request is not None and ready_at is not None and bus.i >= ready_at:
            queue_data(bus, "DATA1", DESCRIPTOR)
            ready_at = None
    assert request == [b for byte in REQUEST for b in usb_ls.lsb_first(byte, 8)]
    ack, nak = (usb_ls.symbols(usb_ls.handshake(n)) for n in ("ACK", "NAK"))
    assert [s for _, s in bus.answers()] == [ack, nak, nak, usb_ls.symbols(usb_ls.data("DATA1", DESCRIPTOR)), ack]
    words = bus.rx_words(1)
    assert len(words) == 2 and words[1] == token_word("OUT")                 # the status stage's empty packet
