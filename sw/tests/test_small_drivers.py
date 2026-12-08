"""The host drivers for MIDI, Wiegand and PS/2 (mimic/drivers/midi.py,
wiegand.py, ps2.py). The programs under them have their own tests, to the
clock, in test_more_protocols.py and test_own_protocols.py; here the
drivers are used the way their docstrings say, both ends on one chip."""
import pytest

from mimic import regs as R
from mimic.asm import assemble
from mimic.drivers.midi import MidiIn, MidiOut
from mimic.drivers.ps2 import Ps2Host, Ps2Keyboard, frame
from mimic.drivers.wiegand import WiegandController, WiegandReader, card26
from util import EXAMPLES, Bench, decode_uart, example

CLK = 1e6


def loopback():
    b = Bench()
    b.bus.write(R.SYSCFG, 1)                     # every pad reads what the chip drives
    return b


# ---- MIDI ---------------------------------------------------------------------------
def midi_pair():
    b = loopback()
    out = MidiOut(b.host, 0, example("uart_tx"), 4, CLK)
    inp = MidiIn(b.host, 1, example("uart_rx"), 4, CLK)
    b.run(400)
    return b, out, inp


def play(b, inp, sends):
    """Each call in `sends`, then time for its bytes to cross, and a look
    at what arrived. (The receiving machine's FIFO holds four bytes: a host
    that sent a long stream without reading would lose some.)"""
    got = []
    for send in sends:
        send()
        b.run(1200)
        got += inp.poll()
    return got


def test_midi_out_to_midi_in():
    b, out, inp = midi_pair()
    mark = len(b.out)
    got = play(b, inp, [lambda: out.note_on(60, 100), lambda: out.note_off(60),
                        lambda: out.control(7, 127, channel=2), lambda: out.program(5, channel=16)])
    assert got == [(0x90, 60, 100), (0x80, 60, 0), (0xB1, 7, 127), (0xCF, 5)]
    # ... and on the wire it is a UART at 31,250 baud: 32 clocks a bit at a million clocks a second
    sent = bytes([0x90, 60, 100, 0x80, 60, 0, 0xB1, 7, 127, 0xCF, 5])
    assert bytes(decode_uart(b.wave(4)[mark:], 32)) == sent


def test_midi_in_puts_a_left_out_status_byte_back():
    b, out, inp = midi_pair()
    # two notes under one status byte, a clock byte in the middle of the second, then a system message
    stream = [[0x90, 60, 100], [62, 0xF8, 101], [0xF0, 1, 2], [0xF7, 64, 1], [0x80, 60]]
    got = play(b, inp, [lambda part=part: out.send(part) for part in stream])
    assert got == [(0x90, 60, 100), (0x90, 62, 101)]          # (the note off is one byte short: not a message yet)
    assert play(b, inp, [lambda: out.send([0])]) == [(0x80, 60, 0)]


# ---- Wiegand ------------------------------------------------------------------------
def test_a_card_from_the_reader_reaches_the_controller():
    b = loopback()
    p = assemble((EXAMPLES / "wiegand.pio").read_text())
    reader = WiegandReader(b.host, 0, p["wiegand_tx"], 0, CLK)
    door = WiegandController(b.host, 1, p["wiegand_rx"], 0, CLK)
    b.run(200)
    cards = [(0x5A, 0x1234), (0x00, 0x0001), (0xFF, 0xFFFF)]
    got = []
    for facility, card in cards:
        reader.send_card(facility, card)
        b.run(26 * 1000 + 3000)                  # a bit is a millisecond
        got += door.cards()
    assert got == cards


def test_a_card_with_a_wrong_parity_bit_is_not_a_card():
    b = loopback()
    p = assemble((EXAMPLES / "wiegand.pio").read_text())
    reader = WiegandReader(b.host, 0, p["wiegand_tx"], 0, CLK)
    door = WiegandController(b.host, 1, p["wiegand_rx"], 0, CLK)
    b.run(200)
    bits = card26(0x12, 0x3456)
    for wrong in (0, 25, 7):
        damaged = list(bits)
        damaged[wrong] ^= 1
        reader.send(damaged)
        b.run(26 * 1000 + 3000)
    assert door.cards() == [None, None, None]
    reader.send(bits)
    b.run(26 * 1000 + 3000)
    assert door.read() == [bits]
    with pytest.raises(ValueError):
        reader.send([1] * 33)


def test_the_card_format():
    bits = card26(0x5A, 0x1234)
    assert len(bits) == 26
    assert sum(bits[:13]) % 2 == 0 and sum(bits[13:]) % 2 == 1       # even over the first half, odd over the second
    assert int("".join(map(str, bits[1:9])), 2) == 0x5A and int("".join(map(str, bits[9:25])), 2) == 0x1234


# ---- PS/2 ---------------------------------------------------------------------------
DATA, CLOCK = 2, 3


def ps2_bench(**how):
    """Two open-drain wires with pull-ups: a wire is low when a pad pulls it."""
    def pads():
        out, oe = b.model.pads_out, b.model.pads_oe
        return sum((0 if (oe >> p) & 1 and not (out >> p) & 1 else 1) << p for p in (DATA, CLOCK))
    b = Bench(pads=pads)
    kb = Ps2Keyboard(b.host, 0, example("ps2_tx"), DATA, CLOCK, CLK)
    pc = Ps2Host(b.host, 1, example("ps2_rx"), DATA, CLK, **how)
    b.run(100)
    return b, kb, pc


def test_keys_typed_on_one_machine_arrive_on_another():
    b, kb, pc = ps2_bench()
    kb.press(0x1C)                               # A
    kb.send(0x5A)                                # Enter, held
    got = []
    for _ in range(30):
        b.run(200)
        got += pc.read()
    assert got == [0x1C, 0xF0, 0x1C, 0x5A]
    clock = [(v >> CLOCK) & 1 for v in b.inp]
    falls = [k for k in range(1, len(clock)) if clock[k - 1] and not clock[k]]
    assert len(falls) == 11 * 4
    assert falls[1] - falls[0] == 78             # 12,800 clock pulses a second: 78 microseconds apart


def test_a_frame_with_wrong_parity_is_reported_as_none():
    b, kb, pc = ps2_bench()
    bits = frame(0x1C)
    bits[9] ^= 1                                 # the parity bit
    b.host.put_blocking(0, sum((1 - bit) << k for k, bit in enumerate(bits)))
    kb.send(0x5A)
    got = []
    for _ in range(20):
        b.run(200)
        got += pc.read()
    assert got == [None, 0x5A]
