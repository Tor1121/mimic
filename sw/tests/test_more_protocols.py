"""Protocols added in one batch on December 7: MIDI, Wiegand, the keyboard's
side of PS/2, LIN, Modbus RTU and DALI. Each program is short, and each is
checked twice: by a check written here from the protocol's definition, and
by sigrok's decoder for it, which nobody here wrote (skipped where
sigrok-cli is not installed)."""
import pytest

import sigrok
from mimic import regs as R
from mimic.asm import assemble
from sigrok import decode, pack
from util import EXAMPLES, Bench, decode_uart, example, pulses, runs, start

needs_sigrok = pytest.mark.skipif(not sigrok.HAVE, reason="sigrok-cli is not installed")


def programs(name):
    return assemble((EXAMPLES / (name + ".pio")).read_text())


# ---- MIDI: a UART at 31,250 bits a second -------------------------------------------
MIDI = bytes([0x90, 0x3C, 0x40,          # note on, channel 1, middle C, velocity 64
              0x80, 0x3C, 0x00,          # note off
              0xB1, 0x07, 0x7F,          # channel 2, controller 7 (volume) to 127
              0xC0, 0x05])               # channel 1, program 5


def midi_line():
    """The project's UART transmitter at eight ticks a bit, a tick of four
    clocks: at a million clocks a second that is 31,250 baud."""
    b = Bench()
    start(b, example("uart_tx"), 0, out_pins=(0, 1), sideset_pins=(0,), out_shift=(True, False, 32),
          clkdiv_int_frac=(4,))
    b.host.sm_set_pindirs(0, 1, 1)
    b.run(100)
    mark = len(b.out)
    for byte in MIDI:
        b.host.put_blocking(0, byte)
    b.run(2500)
    return b.wave(0)[mark:]


def test_midi_bytes():
    assert bytes(decode_uart(midi_line(), 32)) == MIDI


@needs_sigrok
def test_midi_read_by_sigrok():
    out = decode(midi_line(), 1_000_000, "uart:rx=0:baudrate=31250,midi", "midi=text-verbose", channels=1)
    text = " / ".join(out).lower()
    assert "note on" in text and "note off" in text and "program change" in text and "control" in text, out
    assert len(out) == 4


def test_midi_received():
    """And the other way: the project's UART receiver takes a MIDI stream."""
    wave = [1] * 300 + midi_line()              # (at rest while the receiver is set up)
    b = Bench(pads=lambda: (wave[b.model.cycle] if b.model.cycle < len(wave) else 1) << 3)
    start(b, example("uart_rx"), 0, in_pins=(3,), jmp_pin=(3,), in_shift=(True, False, 32), clkdiv_int_frac=(4,))
    assert b.model.cycle < 300
    got = bytearray()
    while b.model.cycle < len(wave) + 200:
        b.run(50)
        while not b.host.rx_empty(0):
            got.append(b.host.get(0) >> 24)
    assert bytes(got) == MIDI


# ---- Wiegand ------------------------------------------------------------------------
def wiegand26(facility, card):
    """The common 26-bit card format: an even parity bit over the first
    twelve data bits, 8 bits of facility code, 16 of card number, an odd
    parity bit over the last twelve."""
    data = (facility << 16) | card
    bits = [(data >> (23 - k)) & 1 for k in range(24)]
    return [sum(bits[:12]) & 1] + bits + [1 - (sum(bits[12:]) & 1)]


def wiegand_bench():
    """Reader on machine 0 (pads 0 and 1), controller on machine 1, the
    chip's loopback between them. A tick is 25 clocks."""
    b = Bench()
    b.bus.write(R.SYSCFG, 1)
    p = programs("wiegand")
    b.host.sm_set_pins(0, 0b11, 0b11)
    b.host.sm_set_pindirs(0, 0b11, 0b11)
    start(b, p["wiegand_tx"], 0, set_pins=(0, 2), out_shift=(False, True, 32), clkdiv_int_frac=(25,))
    start(b, p["wiegand_rx"], 1, in_pins=(0,), jmp_pin=(0,), in_shift=(False, True, 26), clkdiv_int_frac=(5,))
    b.run(100)
    return b


def wiegand_send(b, bits):
    assert len(bits) <= 32
    b.host.put(0, len(bits) - 1)
    b.host.put(0, sum(bit << (31 - k) for k, bit in enumerate(bits)))


CARDS = [(0x5A, 0x1234), (0x00, 0x0001), (0xFF, 0xFFFF), (0x81, 0x8000)]


def test_wiegand_pulses_and_cards():
    b = wiegand_bench()
    for facility, card in CARDS:
        bits = wiegand26(facility, card)
        mark = len(b.out)
        wiegand_send(b, bits)
        b.run(26 * 40 * 25 + 2000)
        d0, d1 = b.wave(0)[mark:], b.wave(1)[mark:]
        assert not any(a == 0 and c == 0 for a, c in zip(d0, d1))         # never both low
        assert set(pulses(d0, 0)) | set(pulses(d1, 0)) == {50}             # every pulse two ticks
        got, at = [], []
        for k in range(1, len(d0)):
            if d0[k - 1] and not d0[k]:
                got.append(0)
                at.append(k)
            if d1[k - 1] and not d1[k]:
                got.append(1)
                at.append(k)
        assert got == bits
        assert {y - x for x, y in zip(at, at[1:])} == {40 * 25}            # a bit every 40 ticks, whichever line
        assert b.host.get(1) == int("".join(map(str, bits)), 2)            # and the controller's machine has the card
    assert b.host.rx_empty(1)


@needs_sigrok
def test_wiegand_read_by_sigrok():
    b = wiegand_bench()
    mark = len(b.out)
    for facility, card in CARDS[:2]:
        bits = wiegand26(facility, card)
        wiegand_send(b, bits)
        b.run(26 * 40 * 25 + 20000)
    out = decode(pack(b.wave(0)[mark:], b.wave(1)[mark:]), 1_000_000, "wiegand:d0=0:d1=1", "wiegand=state",
                 channels=2, idle=3, lead=100)
    assert out == ["26 bits " + "".join(map(str, wiegand26(f, c))) for f, c in CARDS[:2]], out


# ---- PS/2, the keyboard's side ------------------------------------------------------
PS2_DATA, PS2_CLOCK = 2, 3


def ps2_frame(byte):
    """Start bit, eight bits least significant first, odd parity, stop bit."""
    bits = [(byte >> k) & 1 for k in range(8)]
    return [0] + bits + [1 - (sum(bits) & 1)] + [1]


def ps2_bench():
    """The keyboard on machine 0; the project's ps2_rx, the computer's side,
    on machine 1 of the same chip. Two open-drain wires with pull-ups."""
    def pads():
        out, oe = b.model.pads_out, b.model.pads_oe
        return sum((0 if (oe >> p) & 1 and not (out >> p) & 1 else 1) << p for p in (PS2_DATA, PS2_CLOCK))
    b = Bench(pads=pads)
    b.host.sm_set_pins(0, 0, (1 << PS2_DATA) | (1 << PS2_CLOCK))          # a 0 in both latches: a pad that drives pulls low
    start(b, example("ps2_tx"), 0, out_pins=(PS2_DATA, 1), sideset_pins=(PS2_CLOCK,), out_shift=(True, False, 32),
          clkdiv_int_frac=(13,))
    rx = example("ps2_rx")
    start(b, rx, 1, pc=1, in_pins=(PS2_DATA,), in_shift=(True, True, 10))
    b.run(50)
    return b


def ps2_send(b, byte):
    b.host.put_blocking(0, sum((1 - bit) << k for k, bit in enumerate(ps2_frame(byte))))


SCANCODES = [0x1C, 0xF0, 0x1C, 0x00, 0xFF, 0x5A, 0xE0]


def test_ps2_keyboard_to_computer():
    b = ps2_bench()
    got = []

    def take():
        while not b.host.rx_empty(1):
            w = b.host.get(1) >> 22
            byte, parity, stop = w & 0xFF, w >> 8 & 1, w >> 9 & 1
            assert stop and (bin(byte).count("1") + parity) & 1
            got.append(byte)
    for byte in SCANCODES:
        ps2_send(b, byte)
        take()
    for _ in range(12):                          # (four frames wait in the FIFO and one is on its way)
        b.run(400)
        take()
    assert got == SCANCODES
    clock = [(v >> PS2_CLOCK) & 1 for v in b.inp]
    data = [(v >> PS2_DATA) & 1 for v in b.inp]
    assert set(pulses(clock, 0)) == {3 * 13}                               # clock low half a period: 39 clocks
    assert len(pulses(clock, 0)) == 11 * len(SCANCODES)
    assert 3 * 13 in pulses(clock, 1) and min(pulses(clock, 1)) == 3 * 13  # and high as long, or longer between frames
    for k in range(40, len(data) - 40):
        if data[k] != data[k - 1]:                  # the data line moves only while the clock is high: a tick or
            assert all(clock[k - 13:k + 26]), k     # more after it rose, and two ticks before it falls


# sigrok has a PS/2 decoder, but the version installed (0.5.3) prints a frame
# only at a twelfth clock edge, which it takes from the frame after it, and
# then reads that frame one bit out of place. It is not used here; the check
# above is by the project's own ps2_rx, written a week earlier for the
# computer's side.


# ---- LIN ------------------------------------------------------------------------------
def lin_pid(ident):
    """The identifier with its two parity bits (LIN 2.x)."""
    b = [(ident >> k) & 1 for k in range(6)]
    p0 = b[0] ^ b[1] ^ b[2] ^ b[4]
    p1 = 1 - (b[1] ^ b[3] ^ b[4] ^ b[5])
    return ident | p0 << 6 | p1 << 7


def lin_checksum(data, pid=None):
    """The inverted sum with carries added back in; with the protected
    identifier included it is LIN 2's "enhanced" checksum."""
    total = sum(data) + (pid or 0)
    while total > 0xFF:
        total = (total & 0xFF) + (total >> 8)
    return 0xFF - total


def lin_bench():
    b = Bench()
    start(b, example("lin"), 0, out_pins=(0, 1), sideset_pins=(0,), out_shift=(True, False, 32), clkdiv_int_frac=(4,))
    b.host.sm_set_pindirs(0, 1, 1)
    b.run(60)
    return b


def lin_bytes(ident, data):
    """Sync, identifier, data, checksum. Identifiers 0x3C and 0x3D (the
    diagnostic frames) keep the older checksum, over the data alone."""
    pid = lin_pid(ident)
    return [0x55, pid] + list(data) + [lin_checksum(data, None if ident >= 0x3C else pid)]


def lin_frame(b, ident, data):
    b.host.put_blocking(0, 1)                                            # the break
    for byte in lin_bytes(ident, data):
        b.host.put_blocking(0, byte << 1)


LIN_FRAMES = [(0x11, [0x01, 0x02, 0x03, 0x04]), (0x3C, [0xFF] * 8), (0x00, [0x80, 0x7F])]


def test_lin_break_and_bytes():
    b = lin_bench()
    mark = len(b.out)
    for ident, data in LIN_FRAMES:
        lin_frame(b, ident, data)
    b.run(2500)
    wave = b.wave(0)[mark:]
    # cut at the breaks (fourteen bit times low); what follows each is sync,
    # identifier, data and checksum as UART bytes
    at, cuts = 0, []
    for v, n in runs([1] + wave + [1]):
        if v == 0 and n == 14 * 32:
            cuts.append((at - 1, at - 1 + n))               # where the break begins and ends, in `wave`
        at += n
    assert len(cuts) == len(LIN_FRAMES)
    ends = [begin for begin, _ in cuts[1:]] + [len(wave)]
    for (ident, data), (_, begin), end in zip(LIN_FRAMES, cuts, ends):
        assert decode_uart(wave[begin:end] + [1] * 64, 32) == lin_bytes(ident, data)
    # and to the clock: eight ticks (32 clocks) a bit, nine ticks high after a break
    want = []
    for ident, data in LIN_FRAMES:
        want += [0] * (14 * 32) + [1] * 36
        for byte in lin_bytes(ident, data):
            want += [0] * 32 + [v for k in range(8) for v in [(byte >> k) & 1] * 32] + [1] * 32
    first = wave.index(0)
    assert wave[first:first + len(want)] == want


@needs_sigrok
def test_lin_read_by_sigrok():
    b = lin_bench()
    mark = len(b.out)
    for ident, data in LIN_FRAMES:
        lin_frame(b, ident, data)
        b.run(600)
    b.host.put_blocking(0, 1)                    # (sigrok prints a frame when it sees the next one begin)
    b.host.put_blocking(0, 0x55 << 1)
    b.run(1500)
    out = decode(b.wave(0)[mark:], 1_000_000, "uart:rx=0:baudrate=31250,lin", "lin", channels=1, idle=1, lead=100)
    want = []
    for ident, data in LIN_FRAMES:
        want += ["Break condition", "Sync", "ID: %02X Parity: %d (ok)" % (ident, lin_pid(ident) >> 6)]
        want += ["Data: 0x%02X" % v for v in data] + ["Checksum: 0x%02X" % lin_bytes(ident, data)[-1]]
    assert out[:len(want)] == want, out


# ---- Modbus RTU ------------------------------------------------------------------------
def crc16_modbus(data):
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def modbus_bench():
    b = Bench()
    b.host.crc_config(0, 16, 0x8005, init_ones=True)
    b.host.crc_config(1, 16, 0x8005, init_ones=True)
    start(b, example("modbus"), 0, out_pins=(0, 1), sideset_pins=(0,), set_pins=(24, 3), out_shift=(True, False, 32),
          crc=(True,), clkdiv_int_frac=(4,))
    b.host.sm_set_pindirs(0, 1, 1)
    b.run(60)
    return b


def modbus_send(b, data):
    b.host.put_blocking(0, len(data) - 1)
    for byte in data:
        b.host.put_blocking(0, byte)


MODBUS = [bytes([0x01, 0x03, 0x00, 0x00, 0x00, 0x02]),          # read two holding registers from 0: CRC C4 0B, as in every tutorial
          bytes([0x11, 0x06, 0x00, 0x01, 0x00, 0x03]),          # write register 1 = 3
          bytes([0xF7, 0x10, 0x00, 0x10, 0x00, 0x02, 0x04, 0xDE, 0xAD, 0xBE, 0xEF])]


def test_modbus_crc_is_the_chip_s():
    assert crc16_modbus(MODBUS[0]) == 0x0BC4
    b = modbus_bench()
    for frame in MODBUS:
        mark = len(b.out)
        modbus_send(b, frame)
        b.run((len(frame) + 4) * 10 * 32 + 400)
        wave = b.wave(0)[mark:]
        got = bytes(decode_uart([1] + wave, 32))
        crc = crc16_modbus(frame)
        assert got == frame + bytes([crc & 0xFF, crc >> 8]), (got.hex(), frame.hex())
        # and to the clock: 32 clocks a bit; the stop bit before the CRC is one tick longer
        want = []
        for k, byte in enumerate(got):
            want += [0] * 32 + [v for j in range(8) for v in [(byte >> j) & 1] * 32]
            want += [1] * (36 if k == len(frame) - 1 else 32)
        first = wave.index(0)
        assert wave[first:first + len(want)] == want
    assert b.bus.read(R.CRC_CTRL) >> 16 & 7 == 0                          # the unit is off again


@needs_sigrok
def test_modbus_read_by_sigrok():
    b = modbus_bench()
    mark = len(b.out)
    for frame in MODBUS[:2]:
        modbus_send(b, frame)
        b.run((len(frame) + 4) * 10 * 32 + 3000)                         # (a silence of 3.5 bytes ends a frame)
    out = decode(b.wave(0)[mark:], 1_000_000, "uart:tx=0:baudrate=31250,modbus", "modbus", channels=1, idle=1, lead=200)
    text = " / ".join(out)
    assert "CRC correct" in text and "incorrect" not in text.lower(), out
    assert text.count("CRC correct") == 2


# ---- DALI ------------------------------------------------------------------------------
# (The receiver, the lamp and the controller are in test_dali_rx.py.)
def dali_bench():
    b = Bench()
    start(b, example("dali"), 0, set_pins=(0, 1), out_shift=(False, False, 32), clkdiv_int_frac=(4,))
    b.host.sm_set_pins(0, 1, 1)
    b.host.sm_set_pindirs(0, 1, 1)
    b.run(60)
    return b


DALI = [(0xFF, 0x00), (0x03, 0xFE), (0xA5, 0x5A), (0x00, 0x90)]


def dali_word(value, bits, rest=1):
    """Rest before the frame (units of two bit times, less one), the number
    of bits, the start bit, the bits."""
    return (rest - 1) << 30 | bits << 25 | (1 << bits | value) << (24 - bits)


def dali_halves(wave, bits):
    """The frame's bits, read half a bit (32 clocks) at a time from the
    first fall; every half must be 32 clocks to the clock, and the line at
    rest after the frame."""
    first = wave.index(0)                                             # the start bit is a 1: low, then high
    n = 2 * (bits + 1)
    halves = [wave[first + 16 + 32 * k] for k in range(n)]
    out = []
    for a, c in zip(halves[0::2], halves[1::2]):
        assert a != c
        out.append(c)
    assert wave[first:first + n * 32] == [v for h in halves for v in [h] * 32]
    assert set(wave[first + n * 32:]) == {1}
    return out


def test_dali_frames():
    """Half a bit is eight ticks, here 32 clocks: every stretch at one level
    is one or two halves long, and the halves read back as the bits."""
    b = dali_bench()
    for address, data in DALI:
        mark = len(b.out)
        b.host.put(0, dali_word(address << 8 | data, 16))
        b.run(17 * 64 + 400)
        assert dali_halves(b.wave(0)[mark:], 16) == [1] + [(address >> (7 - k)) & 1 for k in range(8)] + [
            (data >> (7 - k)) & 1 for k in range(8)]


def test_dali_frames_of_other_lengths():
    """A lamp's answer has eight bits and a DALI-2 command twenty-four: the
    word says which, so one program sends all of them."""
    b = dali_bench()
    for value, bits in ((0x00, 8), (0xFF, 8), (0xA7, 8), (0x123456, 24), (0xFFFFFF, 24), (0x000000, 24), (0x5, 3)):
        mark = len(b.out)
        b.host.put(0, dali_word(value, bits))
        b.run((bits + 1) * 64 + 400)
        assert dali_halves(b.wave(0)[mark:], bits) == [1] + [(value >> k) & 1 for k in range(bits - 1, -1, -1)]


def test_dali_rests_between_two_commands():
    """Two commands queued at once: the program itself keeps the line high
    for two bit times and a little more (38 ticks) between them."""
    b = dali_bench()
    mark = len(b.out)
    for address, data in ((0x12, 0x34), (0x56, 0x78)):                    # both end in a 0: low in the last half
        b.host.put(0, dali_word(address << 8 | data, 16))
    b.run(2 * 17 * 64 + 600)
    wave = b.wave(0)[mark:]
    first = wave.index(0)
    second = first + 34 * 32 + 38 * 4
    assert set(wave[first + 34 * 32:second]) == {1} and wave[second] == 0 and wave[second - 1] == 1
    assert wave[first + 34 * 32 - 32:first + 34 * 32] == [0] * 32


@needs_sigrok
def test_dali_read_by_sigrok():
    b = dali_bench()
    mark = len(b.out)
    for address, data in DALI:
        b.host.put(0, dali_word(address << 8 | data, 16))
        b.run(17 * 64 + 1500)
    b.host.put(0, dali_word(0xA7, 8))
    b.run(9 * 64 + 1500)
    # half a bit is 32 clocks and DALI's is 416.7 microseconds: 76,800 clocks a second
    out = decode(b.wave(0)[mark:], 76_800, "dali:dali=0", "dali=raw", channels=1, idle=1, lead=200, repeat=4)
    assert [x for x in out if x.startswith(("Raw", "Reply"))] == [
        x for a, d in DALI for x in ("Raw data: %02X" % a, "Raw data: %02X" % d)] + ["Reply: A7"], out
