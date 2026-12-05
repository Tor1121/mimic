"""Towards a low-speed USB device (model only so far): the receiver. The
edge-locked divider, the line coder, the CRC unit and one lookup table,
together, against a host whose clock is a little off."""
import pytest

import usb_ls
from mimic import regs as R
from util import Bench, start

DP, DM = 2, 3

# Two ticks a bit; IN on every other tick, three quarters into the bit.
# SET pins are the units' controls (base 24, four pins: CRC_EN, CRC_SEND,
# CRC_SET, COD_EN). JMP_PIN is lookup table 0: while IRQ flag 4 is clear it
# says "the packet goes on", once it is set it says "the CRC was right".
RECEIVER = """
.program usb_rx_data
.wrap_target
    irq clear 4
    set x, 14
    set pins, 0b1000        ; coder on, at the idle level; CRC off
    wait 1 pin 0            ; D+ rises: the first sync bit
head:
    in pins, 1              ; sync and packet identifier: fifteen bits here ...
    jmp x-- head
    in pins, 1              ; ... and the sixteenth, so that the tick between
    set pins, 0b1101        ; bits is free to switch the CRC on (set B)
payload:
    in pins, 1
    jmp pin payload         ; until both lines are low
    irq set 4               ; from here JMP_PIN is CRC_OK
    jmp pin good
    irq set 1               ; bad packet
    jmp done
good:
    irq set 0               ; good packet
done:
    push                    ; the bits that did not fill a word
    set pins, 0
.wrap
"""


def receiver(line):
    pads = line.pads()
    b = Bench(pads=pads)
    b.line_state = pads.state
    m = b.model
    m.experimental = True
    # table 0 over (RXEND = pin 27, CRC_OK = pin 24, IRQ flag 4 = pin 20, unused)
    m.lut[0] = ((27, 24, 20, 0), sum(1 << i for i in range(16)
                                    if ((i >> 1) & 1 if (i >> 2) & 1 else not i & 1)))
    b.host.crc_config(1, 16, 0x8005, residue=0x800D, init_ones=True, send_inverted=True)
    start(b, RECEIVER, sm=0, set_pins=(R.VPIN_CRC_LSB, 4), in_pins=(DP,), jmp_pin=(28,),
          in_shift=(True, True, 32), clkdiv_int_frac=(8,), edgesync=(), coder=(), crc=(), enable=False)
    return b


def run_line(b, line, extra=400):
    b.line_state["i"] = -1              # the line starts when the machine does
    b.host.set_enabled(1)
    words = []
    for _ in range((len(line.wave) + extra) // 8):
        b.run(8)
        while not b.host.rx_empty(0):
            words.append(b.host.get(0))
    return words


def bits_of(words, n):
    """The first n bits received. Full words hold 32; the last, pushed
    part-filled, holds its bits at the top."""
    out = []
    for k, w in enumerate(words):
        left = n - len(out)
        if left >= 32:
            out += [(w >> i) & 1 for i in range(32)]
        else:
            out += [(w >> (32 - left + i)) & 1 for i in range(left)]
    return out


@pytest.mark.parametrize("off", [-0.0025, 0.0, 0.0025, 0.01])
@pytest.mark.parametrize("payload", [
    [0x80, 0x06, 0x00, 0x01, 0x00, 0x00, 0x12, 0x00],        # GET_DESCRIPTOR(device)
    [0xFF, 0xFF, 0xFF, 0xFF, 0x7E, 0xFD, 0x00, 0xFF],        # plenty of stuff bits
    [],                                                      # zero-length (a status stage)
])
def test_a_data_packet_is_received_unstuffed_and_its_crc_checked(payload, off):
    packet = usb_ls.data("DATA0", payload)
    line = usb_ls.Line(16 * (1 + off), DP, DM).idle(6).send(packet).idle(8)
    b = receiver(line)
    words = run_line(b, line)
    n = 8 + len(packet)                                      # the sync is received too
    assert bits_of(words, n) == usb_ls.SYNC + packet
    assert b.model.irq & 0b11 == 0b01                        # good
    assert b.model.sm[0].pc == 3                             # back at the wait


@pytest.mark.parametrize("flip", [9, 20, 50, 71, 72, 87])
def test_a_damaged_data_packet_is_called_bad(flip):
    packet = usb_ls.data("DATA1", [0x12, 0x01, 0x10, 0x01, 0x00, 0x00, 0x00, 0x08])
    if flip >= 8:
        packet[flip] ^= 1
    line = usb_ls.Line(16.0, DP, DM).idle(6).send(packet).idle(8)
    b = receiver(line)
    run_line(b, line)
    assert b.model.irq & 0b11 == 0b10
