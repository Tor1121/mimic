"""The CRC unit: one bit-serial register for every width and bit order,
driven by a program through virtual pins 24..26 and read through 24 and 25."""
import random

import pytest

from mimic import regs as R

from util import Bench, start

MASK32 = 0xFFFFFFFF


def crc_bits(bits, poly, width, init_ones=False):
    """Reference: the textbook shift register, bits in wire order."""
    reg = (1 << width) - 1 if init_ones else 0
    for b in bits:
        fb = (reg >> (width - 1)) ^ b
        reg = ((reg << 1) & ((1 << width) - 1)) ^ (poly if fb else 0)
    return reg


def lsb_first(data):
    return [(c >> i) & 1 for c in data for i in range(8)]


def msb_first(data):
    return [(c >> i) & 1 for c in data for i in range(7, -1, -1)]


def reflect(v, w):
    return int(format(v, f"0{w}b")[::-1], 2)


CHECK = b"123456789"
# name, width, polynomial, start all ones, bits LSB first, published check value, how it is derived
STANDARD = [
    ("CRC-16/USB", 16, 0x8005, True, True, 0xB4C8, lambda r: reflect(r, 16) ^ 0xFFFF),
    ("CRC-16/MODBUS", 16, 0x8005, True, True, 0x4B37, lambda r: reflect(r, 16)),
    ("CRC-16/XMODEM", 16, 0x1021, False, False, 0x31C3, lambda r: r),
    ("CRC-16/CCITT-FALSE", 16, 0x1021, True, False, 0x29B1, lambda r: r),
    ("CRC-32", 32, 0x04C11DB7, True, True, 0xCBF43926, lambda r: reflect(r, 32) ^ MASK32),
    ("CRC-32/MPEG-2", 32, 0x04C11DB7, True, False, 0x0376E6E7, lambda r: r),
    ("CRC-8/MAXIM (1-Wire)", 8, 0x31, False, True, 0xA1, lambda r: reflect(r, 8)),
    ("CRC-7/MMC (SD commands)", 7, 0x09, False, False, 0x75, lambda r: r),
    ("CRC-15/CAN", 15, 0x4599, False, False, 0x059E, lambda r: r),
    ("CRC-5/USB", 5, 0x05, True, True, 0x19, lambda r: reflect(r, 5) ^ 0x1F),
]

# OUT one bit at a time through the unit; SET pins are the unit's controls
FEED = """
.program feed
    set pins, 1          ; CRC_EN
.wrap_target
    out x, 1
.wrap
"""


def feeder(b, sm, lsb, enable=True):
    return start(b, FEED, sm=sm, set_pins=(R.VPIN_CRC_LSB, 3), out_shift=(lsb, True, 8),
                 host_width=(8,), crc=(), enable=enable)


def feed(b, sm, data):
    for byte in data:
        b.host.put_blocking(sm, byte)          # a narrow word fills the 32 bits, so either end has it
    while not (b.host.tx_empty(sm) and b.model.last[sm].stalled):
        b.run(1)


@pytest.mark.parametrize("name,width,poly,ones,lsb,check,final", STANDARD, ids=[s[0] for s in STANDARD])
def test_published_check_values(name, width, poly, ones, lsb, check, final):
    b = Bench()
    b.host.crc_config(0, width, poly, init_ones=ones)
    feeder(b, 0, lsb)
    feed(b, 0, CHECK)
    got = b.host.crc_value(width)
    assert got == crc_bits((lsb_first if lsb else msb_first)(CHECK), poly, width, ones)
    assert final(got) == check, name


def test_bits_shifted_in_go_through_the_unit_too():
    """IN one bit a clock from a pin; the words pushed say exactly which bits
    were shifted, and the register must be the CRC of those."""
    rng = random.Random(5)
    line = [rng.getrandbits(1) for _ in range(400)]
    t = [0]

    def pads():
        t[0] += 1
        return line[t[0] % len(line)] << 2
    b = Bench(pads=pads)
    b.host.crc_config(0, 16, 0x1021)
    start(b, ".program rx\n set pins, 1\n.wrap_target\n in pins, 1\n.wrap", sm=1, in_pins=(2,),
          set_pins=(R.VPIN_CRC_LSB, 3), in_shift=(False, True, 32), fifo_join=("rx",), crc=())
    b.run(32 * 6 + 1)                 # one clock for the SET, then six words of 32 bits
    b.host.set_enabled(0)
    words = [b.host.get(1) for _ in range(b.host.rx_level(1))]
    bits = [(w >> i) & 1 for w in words for i in range(31, -1, -1)]
    m = b.model.sm[1]                                      # and the bits not yet pushed
    bits += [(m.isr >> i) & 1 for i in range(m.isr_cnt - 1, -1, -1)]
    assert len(words) >= 6
    assert b.host.crc_value(16) == crc_bits(bits, 0x1021, 16)
    assert len(set(words)) > 3                             # the line really carried data


def usb_crc16_wire_bits(data):
    """Data bits followed by the CRC as USB sends it: inverted, top bit first."""
    bits = lsb_first(data)
    c = crc_bits(bits, 0x8005, 16, True) ^ 0xFFFF
    return bits + [(c >> i) & 1 for i in range(15, -1, -1)]


def usb_crc5_wire_bits(value11):
    bits = [(value11 >> i) & 1 for i in range(11)]
    c = crc_bits(bits, 0x05, 5, True) ^ 0x1F
    return bits + [(c >> i) & 1 for i in range(4, -1, -1)]


def bits_to_bytes_lsb(bits):
    bits = bits + [0] * (-len(bits) % 8)
    return [sum(bits[i + k] << k for k in range(8)) for i in range(0, len(bits), 8)]


# Shift in N+1 bits (X counts), then say on IRQ flag 0 or 1 whether CRC_OK is set.
CHECKER = """
.program checker
    pull                 ; bit count - 1, from the host
    mov x, osr
    out null, 32         ; that word is used up
    set pins, {en}       ; CRC_EN (and the parameter set)
loop:
    out y, 1
    jmp x-- loop
    jmp pin good
    irq 1                ; bad
    jmp done
good:
    irq 0
done:
    set pins, 0
halt:
    jmp halt
"""


def check_packet(bits, which):
    """Run the checker over `bits`; return the IRQ flags it raised."""
    b = Bench()
    b.host.crc_config(0, 5, 0x05, residue=0x0C, init_ones=True, send_inverted=True)
    b.host.crc_config(1, 16, 0x8005, residue=0x800D, init_ones=True, send_inverted=True)
    words = [sum(bits[i + k] << k for k in range(min(32, len(bits) - i))) for i in range(0, len(bits), 32)]
    b.host.set_enabled(0)
    start(b, CHECKER.format(en=1 | which << 2), sm=2, set_pins=(R.VPIN_CRC_LSB, 3),
          out_shift=(True, True, 32), jmp_pin=(R.VPIN_CRC_OK,), fifo_join=("tx",), crc=(), enable=False)
    b.host.put(2, len(bits) - 1)
    for w in words:
        b.host.put(2, w)
    b.host.set_enabled(1 << 2)
    b.run(2 * len(bits) + 40)
    assert b.model.vpin_out == 0 and b.model.crc == b.model.crc_init      # disabled again: back at the start value
    return b.model.irq


def test_crc_ok_decides_on_a_usb_data_packet_and_a_token():
    rng = random.Random(9)
    data = [rng.getrandbits(8) for _ in range(8)]
    packet = usb_crc16_wire_bits(data)
    assert check_packet(packet, which=1) == 0b01
    for flip in (0, 17, 63, 64, 79):                       # data bits and CRC bits
        bad = list(packet)
        bad[flip] ^= 1
        assert check_packet(bad, which=1) == 0b10
    token = usb_crc5_wire_bits(0x5A | 0x3 << 7)            # address 0x5A, endpoint 3
    assert check_packet(token, which=0) == 0b01
    for flip in range(16):
        bad = list(token)
        bad[flip] ^= 1
        assert check_packet(bad, which=0) == 0b10
    assert check_packet(token, which=1) == 0b10            # the wrong parameter set does not accept it


# Send N+1 data bits, then 16 bits from the CRC unit, on one pin.
SENDER = """
.program sender
.side_set 1 opt
    pull
    mov x, osr
    out null, 32
    set pins, 0b101          ; CRC_EN, set B
loop:
    out pins, 1
    jmp x-- loop
    set pins, 0b111          ; CRC_SEND
    set x, 15
crc:
    out pins, 1
    jmp x-- crc
    set pins, 0  side 1      ; unit off; line idle
halt:
    jmp halt
"""


def test_crc_send_appends_the_crc_to_what_the_program_sent():
    PIN = 5
    rng = random.Random(3)
    data = [rng.getrandbits(8) for _ in range(11)]
    bits = lsb_first(data)
    b = Bench()
    b.host.crc_config(1, 16, 0x8005, residue=0x800D, init_ones=True, send_inverted=True)
    b.host.crc_config(0, 5, 0x05, residue=0x0C, init_ones=True, send_inverted=True)
    start(b, SENDER, sm=3, set_pins=(R.VPIN_CRC_LSB, 3), out_pins=(PIN, 1), sideset_pins=(PIN,),
          out_shift=(True, True, 32), fifo_join=("tx",), crc=(), enable=False)
    b.host.put(3, len(bits) - 1)
    for i in range(0, len(bits), 32):
        b.host.put(3, sum(bits[i + k] << k for k in range(min(32, len(bits) - i))))
    b.host.set_enabled(1 << 3)
    begin = len(b.out)
    b.run(2 * (len(bits) + 16) + 20)
    wave = b.wave(PIN)[begin:]
    first = 4 + 1                                  # pull, mov, out null, set; a pin written in t is seen in t+1
    sent = wave[first:first + 2 * len(bits):2]
    assert sent == bits
    tail = first + 2 * len(bits) + 2               # two SETs between the loops
    crc_sent = wave[tail:tail + 32:2]
    assert sent + crc_sent == usb_crc16_wire_bits(data)
    assert b.model.sm[3].osr_cnt == 88 % 32        # the sixteen OUTs of the CRC left the OSR and its count alone
    assert b.host.tx_empty(3) and not b.model.last[3].stalled


def test_only_attached_machines_and_only_one_bit_shifts():
    b = Bench()
    b.host.crc_config(0, 16, 0x1021)
    start(b, FEED, sm=0, set_pins=(R.VPIN_CRC_LSB, 3), out_shift=(False, True, 8), host_width=(8,))
    feed(b, 0, CHECK)
    assert b.model.vpin_out == 0 and b.host.crc_value(16) == 0      # not attached: pins 24 to 26 are not there
    assert b.model.pin_vector(0) >> R.VPIN_CRC_LSB == 0             # and the unit's two input pins read low
    b = Bench()
    b.host.crc_config(0, 16, 0x1021)
    start(b, FEED.replace("out x, 1", "out x, 2"), sm=0, set_pins=(R.VPIN_CRC_LSB, 3),
          out_shift=(False, True, 8), host_width=(8,), crc=())
    feed(b, 0, CHECK)
    assert b.host.crc_value(16) == 0                                # two bits at a time: not for this unit


def test_the_start_value_covers_exactly_the_width():
    b = Bench()
    for width, poly in ((5, 0x05), (7, 0x09), (16, 0x8005), (32, 0x04C11DB7)):
        b.host.crc_config(0, width, poly, init_ones=True)
        b.run(3)
        assert b.bus.read(R.CRC_VALUE) == (MASK32 << (32 - width)) & MASK32
        b.host.crc_config(0, width, poly, init_ones=False)
        b.run(3)
        assert b.bus.read(R.CRC_VALUE) == 0


def test_two_attached_machines_in_one_clock_the_higher_one_steps():
    b = Bench()
    b.host.crc_config(0, 16, 0x1021)
    for sm, src in ((1, "set x, 0"), (2, "set x, 1")):
        start(b, f".program p\n {src}\n set pins, 1\n.wrap_target\n in x, 1\n.wrap", sm=sm,
              set_pins=(R.VPIN_CRC_LSB, 3), in_shift=(False, False, 32), crc=(), enable=False)
    b.host.set_enabled(0b110)
    b.run(2 + 40)
    assert b.host.crc_value(16) == crc_bits([1] * 40, 0x1021, 16)
