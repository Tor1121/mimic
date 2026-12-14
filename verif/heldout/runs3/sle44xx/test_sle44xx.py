"""Run from the root with sw and sw/tests on PYTHONPATH and the pinned decoder."""
import random
from pathlib import Path

import pytest
import sigrok
from mimic.asm import assemble
from mimic.sim import Sim

from driver import CARD_IO, CLK, RST, IFD_IO, Reader, load_card

SOURCE = Path(__file__).with_name("sle44xx.pio").read_text()
DATA = (1 << CARD_IO) | (1 << IFD_IO)
ATR = bytes.fromhex("a2 13 10 91")  # figure 13, structure 1
RATE = 40_000_000


def bench(memory, source=SOURCE):
    def pads():
        # CLK and RST read back. Tie together the two open drains.
        if not sim.out:
            return DATA
        return sim.out[-1] | (0 if sim.oe[-1] & DATA else DATA)

    sim = Sim(pads=pads)
    programs = assemble(source)
    load_card(sim.host, programs, memory)
    reader = Reader(sim.host, programs)
    sim.run(4000)  # allow 100 us for power-on
    return sim, reader


def decode(sim, external=False):
    sim.run(1000)
    assert not any(out & DATA for out in sim.out)
    assert not any(oe & DATA == DATA for oe in sim.oe)
    io = sim.line(IFD_IO) if external else [int(not (oe & DATA)) for oe in sim.oe]
    samples = sigrok.pack(sim.wave(RST), sim.wave(CLK), io)
    lines = sigrok.decode(samples, RATE, "sle44xx:rst=0:clk=1:io=2",
                          "sle44xx=reset_sym:start_sym:stop_sym:atr_byte:cmd_byte:out_byte:proc_data")
    print(lines)
    return lines


def fields(label, data):
    return [f"{label}: {b:02x}" for b in data]


def check_content(lines, transactions):
    expected = ["Reset", *fields("Answer To Reset", ATR)]
    for command, reply in transactions:
        expected.extend(["Start", *fields("Command", command), "Stop"])
        if isinstance(reply, bytes):
            expected.extend(fields("Outgoing data", reply))
        else:
            # Sigrok prints one more than the number of falling edges
            # including clock 0. Check time and its reported count too.
            duration = (reply - 1) * 0.02
            expected.append(f"Processing: {duration:.2f} ms, {reply + 1} clocks, I/O 1")
    assert lines == expected


def edges(sim, start, pin):
    mask = 1 << pin
    return [i for i in range(start, len(sim.out)) if (sim.out[i - 1] ^ sim.out[i]) & mask]


def timing(sim, start, response, reset=False):
    # Figures 14-17. Check half cycles and open-drain ownership as well
    # as content, including the falling edge that returns the line to Z.
    clock = edges(sim, start, CLK)
    if reset:
        assert len(clock) == 66
        up, down = edges(sim, start, RST)
        assert (clock[0] - up, clock[1] - clock[0], down - clock[1]) == (400, 400, 400)
        assert clock[2] - down == 400
        assert not any(e & (1 << IFD_IO) for e in sim.oe[start:])
        clock = clock[2:]
        first = down
    else:
        assert not edges(sim, start, RST)
        # start pulse, 24 data pulses, stop pulse (also clock 0)
        length = len(response) * 8 + 1 if isinstance(response, bytes) else response
        assert len(clock) == 2 * (25 + length)
        changes = [i for i in range(start, len(sim.oe))
                   if (sim.oe[i - 1] ^ sim.oe[i]) & (1 << IFD_IO)]
        assert changes[0] == clock[0] + 200
        assert changes[-1] == clock[50] + 200
        assert set(changes[1:-1]) <= {t + 50 for t in clock[1:50:2]}
        assert not any(e & (1 << CARD_IO) for e in sim.oe[start:clock[51]])
        first = clock[51]
    assert all(b - a == 400 for a, b in zip(clock, clock[1:]))
    # Allow 2.5 us for card data to settle at each falling edge.
    transitions = [i for i in range(start, len(sim.oe))
                   if (sim.oe[i - 1] ^ sim.oe[i]) & (1 << CARD_IO)]
    for i in transitions:
        assert i >= first and (i - first) % 800 <= 100
    if isinstance(response, int):
        assert len(transitions) == 2
        assert transitions[0] <= first + 100
        assert clock[-1] <= transitions[1] <= clock[-1] + 100


def cases():
    rng = random.Random(0x44324442)
    for mode, address in enumerate((250, 255, 252)):
        memory = bytearray(rng.randbytes(256))
        memory[:4] = ATR
        new = rng.randrange(1, 255)
        # Exercise both passes, erase only, write only (section 2.1).
        memory[address] = (new ^ 255, 0, 255)[mode]
        yield bytes(memory), address, new, (255, 124, 124)[mode]


@pytest.mark.parametrize("memory,address,new,clocks", cases(), ids=["both", "erase", "write"])
def test_transactions(memory, address, new, clocks):
    sim, reader = bench(memory)
    start = len(sim.out)
    assert reader.reset() == ATR
    timing(sim, start, ATR, reset=True)
    after = bytearray(memory)
    after[address] = new
    transactions = [
        ((0x34, 0, 0), bytes(4)),
        ((0x30, address, 0), memory[address:]),
        ((0x38, address, new), clocks),
        ((0x30, address, 0), bytes(after[address:])),
    ]
    for command, expected in transactions:
        start = len(sim.out)
        assert reader.command(*command) == expected
        timing(sim, start, expected)
    check_content(decode(sim), transactions)
    assert sim.host.store_read(0, 256) == list(after)


def test_protected():
    memory, *_ = next(cases())
    sim, reader = bench(memory)
    assert reader.reset() == ATR
    transactions = [((0x38, 1, 0), 3), ((0x3C, 1, memory[1]), 3)]
    for command, expected in transactions:
        start = len(sim.out)
        assert reader.command(*command) == expected
        timing(sim, start, expected)
    check_content(decode(sim), transactions)
    assert sim.host.store_read(0, 256) == list(memory)


@pytest.mark.parametrize("role", ["reader", "card"])
def test_wrong_program(role):
    # Keep framing intact. Skip every other command bit on the reader
    # or omit the open-drain inversion on the card.
    memory, address, *_ = next(cases())
    if role == "reader":
        broken = SOURCE.replace("out pindirs, 1", "out pindirs, 2", 1)
    else:
        broken = SOURCE.replace("mov osr, ~osr", "mov osr, osr")
    assert broken != SOURCE
    sim, reader = bench(memory, broken)
    reader.reset()
    command = (0x30, address, 0)
    reader.command(*command)
    lines = decode(sim)
    if role == "reader":
        sent = [s for s in lines if s.startswith("Command:")]
        assert len(sent) == 3 and sent != fields("Command", command)
    else:
        inverted = bytes(b ^ 255 for b in memory[address:])
        sent = [s for s in lines if s.startswith("Outgoing data:")]
        assert sent == fields("Outgoing data", inverted)
    with pytest.raises(AssertionError):
        check_content(lines, [(command, memory[address:])])


def test_reader_over_spi():
    """Script card inputs for the extra 4442 formats. No security logic.
    Only the reader runs on Mimic in this test. End a main read early.
    """
    previous = 0
    level = 1
    response = iter(())

    def pads():
        nonlocal previous, level
        out = sim.out[-1] if sim.out else 0
        falling = previous & ~out
        if out & (1 << RST):
            level = 1
        elif falling & ((1 << CLK) | (1 << RST)):
            level = next(response, 1)
        previous = out
        return level << IFD_IO

    def bits(data):
        return [(byte >> i) & 1 for byte in data for i in range(8)]

    sim = Sim(pads=pads, spi=True, store=False)
    reader = Reader(sim.host, assemble(SOURCE))
    response = iter(bits(ATR))
    assert reader.reset() == ATR
    transactions = [
        ((0x31, 0, 0), bytes([7, 0, 0, 0])),
        ((0x39, 0, 6), 124),
        ((0x33, 1, 0x12), 3),
        ((0x33, 2, 0x34), 3),
        ((0x33, 3, 0x56), 3),
    ]
    for command, reply in transactions:
        # The 26th falling edge (stop pulse) starts outgoing or busy.
        levels = bits(reply) if isinstance(reply, bytes) else [0] * (reply - 1)
        response = iter([1] * 25 + levels)
        assert reader.command(*command) == reply
    check_content(decode(sim, external=True), transactions)

    start = len(sim.out)
    response = iter([1] * 25 + bits(b"\x96\x00\x00"))
    assert reader.command(0x30, 0x80, length=2) == b"\x96\x00"
    up, down = edges(sim, start, RST)
    clock = edges(sim, start, CLK)
    assert len(clock) == 2 * (26 + 16)
    assert up > clock[-1] and down - up == 400
    assert sim.line(IFD_IO)[down] == 1
