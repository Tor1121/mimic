"""The CRC unit: one bit-serial register for every width and bit order,
driven by a program through virtual pins 24..26 and read through 24 and 25."""
import random

import pytest

from mimic import regs as R

from util import Bench, runs, start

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


@pytest.mark.parametrize("bank,check", [(0, 0x7979BD), (1, 0x1F23B8)])
def test_flexray_check_values(bank, check):
    """CRC-24/FLEXRAY-A and -B, starting on the very first OUT after SET."""
    b = Bench()
    for which, seed in enumerate((0xFEDCBA, 0xABCDEF)):
        b.host.crc_config(which, 24, 0x5D6DCB, init=seed, residue=check)
    start(b, FEED.replace("pins, 1", f"pins, {1 | bank << 2}"),
          set_pins=(24, 3), out_shift=(False, True, 8), host_width=(8,), crc=(), tx=CHECK[:1])
    feed(b, 0, CHECK[1:])
    assert b.host.crc_value(24) == check
    assert b.model.crc_ok


def test_start_words_are_independent_and_reloaded_only_on_enable():
    b = Bench()
    start(b, ".program park\nhere:\n jmp here", set_pins=(24, 3), crc=())
    rng = random.Random(24)
    for width in range(1, 33):
        seed = rng.getrandbits(width)
        b.host.crc_config(0, width, 1, init=seed)
        b.host.crc_config(1, width, 1, init_ones=True)
        b.host.sm_exec(0, 0xE000)  # SET pins, 0
        b.host.sm_exec(0, 0xE001)  # enable A
        b.run(3)
        assert b.bus.read(R.CRC_REG) == seed << (32 - width)
        b.host.crc_config(0, width, 1, init=0)
        b.host.sm_exec(0, 0xE005)  # select B while running
        b.run(3)
        assert b.host.crc_value(width) == seed
        b.host.sm_exec(0, 0xE000)
        b.host.sm_exec(0, 0xE005)
        b.run(3)
        assert b.host.crc_value(width) == (1 << width) - 1
        b.host.sm_exec(0, 0xE000)
        b.host.sm_exec(0, 0xE001)
        b.run(3)
        assert b.host.crc_value(width) == 0
    b.host.clear()
    b.host.crc_config(1, 5, 5)
    assert b.bus.read(R.CRC_CTRL) & R.CRC_CTRL_WMASK == 0


def test_invalid_start_value_is_refused_before_any_writes():
    b = Bench()
    before = b.model.cycle
    for value, ones in [(-1, False), (1 << 11, False), (0, True)]:
        with pytest.raises(ValueError):
            b.host.crc_config(0, 11, 0x385, init=value, init_ones=ones)
    assert b.model.cycle == before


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
    start(b, ".program receive\n set pins, 1\n.wrap_target\n in pins, 1\n.wrap", sm=1, in_pins=(2,),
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
    start(b, ".program on\n set pins, 1\nhalt:\n jmp halt", sm=0, set_pins=(R.VPIN_CRC_LSB, 3), crc=())
    for width, poly in ((5, 0x05), (7, 0x09), (16, 0x8005), (32, 0x04C11DB7)):
        for ones in (True, False):
            b.host.crc_config(0, width, poly, init_ones=ones)
            b.host.sm_exec(0, 0xE000)             # set pins, 0: off ...
            b.host.sm_exec(0, 0xE001)             # ... and on again, which loads the start value
            b.run(3)
            assert b.bus.read(R.CRC_REG) == ((MASK32 << (32 - width)) & MASK32 if ones else 0)


def test_the_result_stays_readable_after_the_unit_is_switched_off():
    b = Bench()
    b.host.crc_config(0, 16, 0x1021)
    feeder(b, 0, lsb=False)
    feed(b, 0, CHECK)
    b.host.sm_exec(0, 0xE000)                     # set pins, 0
    b.run(3)
    assert b.model.vpin_out == 0 and b.host.crc_value(16) == 0x31C3
    assert b.model.crc == 0                       # while what the next run will start from is the start value


def test_side_set_can_drive_the_controls_and_other_writes_cannot():
    # side-set base 25: one side-set bit is CRC_SEND
    b = Bench()
    b.host.crc_config(0, 16, 0x1021)
    start(b, ".program p\n.side_set 1 opt\n set pins, 1\n nop side 1\n nop side 0\nhalt:\n jmp halt",
          sm=1, set_pins=(R.VPIN_CRC_LSB, 3), sideset_pins=(R.VPIN_CRC_SEND,), crc=(), enable=False)
    seen = [0]
    b.host.set_enabled(1 << 1)
    for _ in range(6):
        b.run(1)
        if b.model.vpin_out != seen[-1]:
            seen.append(b.model.vpin_out)
    assert seen == [0, 0b001, 0b011, 0b001]
    # OUT PINS and MOV PINS at the same base do not reach them
    b = Bench()
    start(b, ".program p\n mov pins, !null\n out pins, 3\nhalt:\n jmp halt", sm=1, tx=[7],
          out_pins=(R.VPIN_CRC_LSB, 3), out_shift=(True, True, 32), crc=())
    b.run(6)
    assert b.model.vpin_out == 0
    # a SET whose base is below 24 does not either, even if its pins run past 24
    b = Bench()
    start(b, ".program p\n set pins, 31\nhalt:\n jmp halt", sm=1, set_pins=(22, 5), crc=())
    b.run(4)
    assert b.model.vpin_out == 0


def test_the_unit_belongs_to_the_machine_that_switched_it_on():
    feed_ones = ".program p\n set x, 1\n set pins, 1\n.wrap_target\n in x, 1\n.wrap"
    feed_zeros_and_meddle = ".program p\n set x, 0\n set pins, 1\n.wrap_target\n in x, 1\n set pins, 0\n.wrap"
    # both raise CRC_EN in the same clock: the lower-numbered machine gets the unit
    b = Bench()
    b.host.crc_config(0, 16, 0x1021)
    start(b, feed_ones, sm=1, set_pins=(R.VPIN_CRC_LSB, 3), in_shift=(False, False, 32), crc=(), enable=False)
    start(b, feed_zeros_and_meddle, sm=2, set_pins=(R.VPIN_CRC_LSB, 3), in_shift=(False, False, 32), crc=(),
          enable=False)
    b.host.set_enabled(0b110)
    b.run(2 + 40)
    # machine 2 shifts zeros in every other clock and writes the controls: neither counts
    assert b.model.vpin_out == 1 and b.model.crc_owner == 1
    assert b.host.crc_value(16) == crc_bits([1] * 40, 0x1021, 16)
    # the higher-numbered machine first: now it is the owner, and can switch the unit off
    b = Bench()
    b.host.crc_config(0, 16, 0x1021)
    start(b, feed_zeros_and_meddle, sm=2, set_pins=(R.VPIN_CRC_LSB, 3), in_shift=(False, False, 32), crc=())
    b.run(1)
    start(b, feed_ones, sm=1, set_pins=(R.VPIN_CRC_LSB, 3), in_shift=(False, False, 32), crc=())
    assert b.model.vpin_out == 0 and b.model.crc_owner == 2     # machine 2 switched its unit off again
    b.run(40)
    assert b.model.vpin_out == 1 and b.model.crc_owner == 1     # free, so machine 1 took it, and keeps it


# ---- the example programs: a sender and a receiver on one line -------------
LINE = 13


def crc_pair(sender_attached):
    """crc_send on machine 3 and crc_check on machine 2, joined by the internal
    loopback, both at four clocks a cycle (sixteen a bit)."""
    from util import EXAMPLES
    from mimic.asm import assemble
    progs = assemble((EXAMPLES / "crc.pio").read_text())
    b = Bench()
    b.bus.write(R.SYSCFG, 1)
    b.host.crc_config(1, 16, 0x8005, residue=0x800D, init_ones=True, send_inverted=True)
    start(b, progs["crc_send"], sm=3, set_pins=(R.VPIN_CRC_LSB, 3), out_pins=(LINE, 1),
          sideset_pins=(LINE,), out_shift=(True, True, 32), fifo_join=("tx",), clkdiv_int_frac=(4,),
          crc=(sender_attached,), enable=False)
    start(b, progs["crc_check"], sm=2, set_pins=(R.VPIN_CRC_LSB, 3), in_pins=(LINE,),
          jmp_pin=(R.VPIN_CRC_OK,), in_shift=(True, True, 32), clkdiv_int_frac=(4,),
          crc=(not sender_attached,), enable=False)
    b.host.sm_set_pins(3, 1 << LINE, 1 << LINE)
    return b


def send_bits(b, sm, count_word, bits):
    b.host.put(sm, count_word)
    for i in range(0, len(bits), 32):
        b.host.put(sm, sum(bits[i + k] << k for k in range(min(32, len(bits) - i))))


def line_bits(wave, n, clocks_per_bit=16):
    """The n bits after the first start bit, sampled in the middle."""
    edge = next(i for i in range(1, len(wave)) if wave[i - 1] == 1 and wave[i] == 0)
    return [wave[edge + clocks_per_bit * (k + 1) + clocks_per_bit // 2] for k in range(n)]


def test_example_sender_appends_the_crc():
    rng = random.Random(21)
    data = [rng.getrandbits(8) for _ in range(9)]
    bits = lsb_first(data)
    b = crc_pair(sender_attached=True)
    send_bits(b, 3, len(bits) - 2, bits)
    begin = len(b.out)
    b.host.set_enabled(1 << 3)
    b.run(16 * (len(bits) + 16 + 4))
    wave = b.wave(LINE)[begin:]
    assert line_bits(wave, len(bits) + 16) == usb_crc16_wire_bits(data)
    assert all(n % 16 == 0 for _, n in runs(wave))         # every bit is four cycles, the CRC's first one too
    assert set(wave[-32:]) == {1}                          # idle again
    assert b.model.vpin_out == 0


@pytest.mark.parametrize("flip", [None, 0, 37, 71, 72, 87])
def test_example_receiver_tells_a_good_packet_from_a_bad_one(flip):
    """The sender is not attached here, so its sixteen last OUTs take the CRC
    from the FIFO like any other bits: the host can damage it."""
    rng = random.Random(22)
    data = [rng.getrandbits(8) for _ in range(9)]
    packet = usb_crc16_wire_bits(data)
    if flip is not None:
        packet[flip] ^= 1
    b = crc_pair(sender_attached=False)
    send_bits(b, 3, len(packet) - 16 - 2, packet)
    b.host.put(2, len(packet) - 1)
    b.host.set_enabled(0b1100)
    b.run(16 * (len(packet) + 8))
    assert b.model.irq == (0b01 if flip is None else 0b10)
    words = [b.host.get(2) for _ in range(3)]
    got = [(words[k // 32] >> (k % 32)) & 1 for k in range(64)] \
        + [(words[2] >> (32 - 24 + k)) & 1 for k in range(24)]       # the last 24 bits, pushed part-filled
    assert got == packet
    assert b.model.vpin_out == 0
