"""Run from the repository root with sw and sw/tests on PYTHONPATH."""
import random
from pathlib import Path

import pytest

from mimic.asm import assemble
from mimic.sim import Sim
from sigrok import decode

from driver import Reader, ReadWordRx, Tag

SOURCE = Path(__file__).with_name("em4305.pio").read_text()
PROGRAMS = assemble(SOURCE)
FIELD, LOAD = 12, 13
CLOCK = 40_000_000


def examples():
    rng = random.Random(4305)
    return [(a, rng.getrandbits(32)) for a in rng.sample(range(5, 14), 3)]


# Independent transcription of Tables 11 and 12 in chronological order.
def even(bits):
    return bits + str(bits.count("1") % 2)


def address_bits(address):
    return even(f"{address:04b}"[::-1] + "00")


def data_bits(word):
    rows = [f"{byte:08b}"[::-1] for byte in word.to_bytes(4, "little")]
    columns = "".join(str(col.count("1") % 2) for col in zip(*rows))
    return "".join(map(even, rows)) + columns + "0"


def capture(name, address=None, word=None, *, prog=PROGRAMS["em4305_reader"],
            clock=CLOCK, period=320):
    """Model clock and clocks per RF cycle. No host traffic during the frame."""
    sim = Sim()
    reader = Reader(sim.host, prog, FIELD, clk_hz=clock, field_hz=clock / period)
    sim.run(clock // 250)  # 4 ms of uninterrupted field before the first stop
    reader.send(name, address, word)
    size = {"write": 57, "read": 12}.get(name, 50)
    sim.run((55 + 32 * size + 400) * period)
    wave = sim.wave(FIELD)
    options = (f"em4305:data=0:coilfreq={round(clock / period)}"
               ":em4100_decode=off:w_zero_on_min=14")
    lines = decode(wave, clock, options)
    print(name, address, word, lines)
    return wave, lines


def check_carrier(wave, bits, period):
    """Check every half cycle, including boundaries, independently of sigrok."""
    on = bytes([1]) * (period // 2) + bytes(period // 2)
    off = bytes(period)
    signal = bytes(wave)
    start = signal.index(on)
    gap = signal.index(off * 55, start) + period // 2
    assert gap - start >= 400 * period
    assert signal[start:gap] == on * ((gap - start) // period)
    frame = off * 55 + b"".join(on * 32 if b == "1" else on * 18 + off * 14
                               for b in bits)
    assert signal[gap:gap + len(frame)] == frame
    tail = signal[gap + len(frame):]
    assert len(tail) >= 300 * period
    assert tail == (on * (len(tail) // period + 1))[:len(tail)]


def decoded_bits(lines):
    return "".join(x for x in lines if x in ("0", "1"))


def decoded_word(lines):
    # The judge prints the first bit of each row at the left. D0 is the LSB.
    rows = [int(x[6:], 16) for x in lines if x.startswith("Data: ")]
    assert len(rows) == 4, lines
    return int.from_bytes(bytes(int(f"{x:08b}"[::-1], 2) for x in rows), "little")


def accepted(lines, address, word):
    return (lines.count("Write word") == 1 and f"Addr: {address}" in lines
            and lines.count("Row parity OK") == 6 and "Column parity OK" in lines
            and "Stop bit" in lines and decoded_word(lines) == word
            and decoded_bits(lines) == "00101" + address_bits(address) + data_bits(word))


@pytest.mark.parametrize("address,word", examples())
def test_write(address, word):
    wave, lines = capture("write", address, word)
    check_carrier(wave, "00101" + address_bits(address) + data_bits(word), 320)
    assert accepted(lines, address, word)


def test_wrong_program():
    address, word = examples()[0]
    broken = SOURCE.replace("jmp y-- send_one", "jmp !y send_one")
    assert broken != SOURCE
    prog = assemble(broken)["em4305_reader"]
    _, lines = capture("write", address, word, prog=prog)
    assert "First field stop" in lines and decoded_bits(lines).startswith("11010")
    assert "Write word" not in lines and not accepted(lines, address, word)


def test_fast_field():
    address, word = examples()[0]
    wave, lines = capture("write", address, word, period=268)
    check_carrier(wave, "00101" + address_bits(address) + data_bits(word), 268)
    assert accepted(lines, address, word)


@pytest.mark.parametrize("name,code,word", [
    ("login", "0011", 0x12344567),
    ("protect", "1100", 0x5800),
    ("disable", "1010", None),
    ("read", "1001", None),
])
def test_other_commands(name, code, word):
    # Same RF frequency and PIO ticks, fewer model clocks per tick.
    address = 6 if name == "read" else None
    wave, lines = capture(name, address, word, clock=1_000_000, period=8)
    if address is None:
        expected = 0xffffffff if name == "disable" else word
        assert name.capitalize() in lines and decoded_word(lines) == expected
        assert "Column parity OK" in lines and "Stop bit" in lines
        args = data_bits(expected)
    else:
        args = address_bits(address)
    bits = "0" + code + args
    check_carrier(wave, bits, 8)
    assert decoded_bits(lines) == bits


def test_read_reply():
    # FIELD and LOAD are adjacent. Wire them directly to inputs 0 and 1.
    sim = Sim(pads=lambda: (sim.out[-1] >> FIELD) & 3 if sim.out else 0)
    reader = Reader(sim.host, PROGRAMS["em4305_reader"], FIELD)
    rx = ReadWordRx(sim.host, PROGRAMS["em4305_receive"], 1)
    address, word = examples()[1]
    Tag(sim.host, PROGRAMS["em4305_tag"], 0, LOAD, address, word)
    sim.run(CLOCK // 250)
    reader.send("read", 6)  # not our address
    sim.run((55 + 32 * 12 + 2000) * 320)
    assert not any(sim.wave(LOAD))
    begin = len(sim.out)
    reader.send("read", address)
    sim.run((55 + 32 * 12 + 2000) * 320)
    signal = bytes(sim.wave(FIELD)[begin:])
    reply = bytes(sim.wave(LOAD)[begin:])
    gap = signal.index(bytes(55 * 320)) + 160
    end = gap + (55 + 32 * 12) * 320
    half = 16 * 320
    # First preamble bit is zero (low then high). Allow input synchronisation
    # and up to one 2 us tag tick to detect the return of the field.
    start = reply.index(1) - half
    assert 0 <= start - end - 586 * 40 <= 80 + 3
    bits = "00001010" + data_bits(word)
    manchester = b"".join(bytes([int(b)]) * half + bytes([1 - int(b)]) * half
                          for b in bits)
    assert reply[start:start + len(manchester)] == manchester
    assert not any(reply[start + len(manchester):])
    assert rx.read(timeout=10) == word
