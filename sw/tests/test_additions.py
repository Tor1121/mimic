"""Paired wire trials for docs/what-each-addition-buys.md.

All changes go through the bus. Run with -p recorder for clock-by-clock
Verilog comparisons, including the alternative programs.
"""
import re
import zlib

import pytest

from mimic import regs as R
from mimic.asm import assemble_one
from mimic.drivers.dali import DaliRx, frame
from mimic.drivers.ethernet import EthernetTx, frame_words
from mimic.drivers.hdlc import HdlcTx
from mimic.peers_eth import wire_bits
from mimic.sim import Sim
import test_dali_rx as dali
import test_ethernet as eth
import test_ethernet_rx as rx
import test_hdlc as hdlc
import test_own_protocols as ps2
from util import EXAMPLES, drive, example, start


PAGE = (EXAMPLES.parents[1] / "docs/what-each-addition-buys.md").read_text()


def figures(title, row, prose):
    """Check every numeric result in both places it appears, in order.
    Strip link destinations so that program and file names are free to change."""
    def numbers(text):
        visible = re.sub(r"\]\([^)]+\)", "]", text)
        return tuple(int(n.replace(",", "")) for n in re.findall(r"\b\d+(?:,\d{3})*\b", visible))

    line = next(line for line in PAGE.splitlines() if line.startswith("| " + title + " |"))
    section = PAGE.split("## " + title + "\n")[1].split("\n## ")[0].split("\n---")[0]
    assert numbers(line) == row
    assert numbers(section) == prose


def check_burst(b, begin, data):
    pair = [(o >> eth.TD & 1, o >> (eth.TD + 1) & 1, e >> eth.TD & 3 == 3)
            for o, e in zip(b.out[begin:], b.oe[begin:])]
    assert eth.decode(pair) == wire_bits(data)


def transmit(n, relays, stream):
    """Keep the same sender and Manchester clock. Pre-fill every FIFO
    possible before GO, then service a full queue as soon as room appears."""
    b = Sim()
    h = b.host
    if relays:
        EthernetTx(h, rx.TX, eth.TD)
    else:
        p = rx.TX["ethernet_tx"]
        start(b, p, 3, out_pins=(eth.TD, 2), set_pins=(eth.TD, 2),
              sideset_pins=(R.VPIN_CRC_LSB,), out_shift=(True, True, 16 if stream else 32),
              fifo_join=("tx",), coder=(), crc=(), watchdog=(p.public["beat"], 18))
        h.coder_config(False, 0, 0, manchester=True)
        for bank in (0, 1):
            h.crc_config(bank, 32, 0x04C11DB7, residue=0xC704DD7B,
                         init_ones=True, send_inverted=True)
    data = eth.frame_of(n)
    words = frame_words(data)
    first = 0 if relays else 3
    if stream:
        # Split into halfwords, omitting any final padding halfword.
        words = [word >> shift & 65535 for word in words for shift in (0, 16)][:6 + n // 2]
        h.store_write(0, words)
        h.stream_tx(first, 0, len(words))
        pending = []
    else:
        pending = words.copy()
        while pending and not h.tx_full(first):
            h.put(first, pending.pop(0))
            b.run(32)  # let the last word travel all the way down the chain
    b.run(100)
    assert h.tx_full(first)
    begin = len(b.out)
    b.bus.write(R.IRQ_FORCE, 1 << EthernetTx.GO)
    for word in pending:
        h.put_blocking(first, word)
    b.run(len(wire_bits(data)) * 2 + 100)
    check_burst(b, begin, data)
    assert h.stream_left() == (0, False)
    return len(words), len(pending), bin(b.bus.read(R.CTRL) & 15).count("1")


def test_links():
    n = 144
    words, linked, machines = transmit(n, True, False)
    assert (words, linked, machines) == (39, 0, 4)
    count, direct, machines = transmit(n, False, False)
    assert (count, direct, machines) == (words, 30, 1)
    stored, writes, machines = transmit(n, False, True)
    assert (stored, writes, machines) == (78, 0, 1)
    figures("FIFO links", (n, linked, direct), (words, count - direct, direct, stored))


def test_stream():
    n = 1514
    stored, writes, machines = transmit(n, False, True)
    count, refills, chain = transmit(n, True, False)
    direct, single, alone = transmit(n, False, False)
    assert (stored, writes, machines) == (763, 0, 1)
    assert (count, refills, chain) == (382, 343, 4)
    assert (direct, single, alone) == (count, 373, 1)
    figures("Store", (n, machines, writes, chain, refills),
            (stored, count, count - refills, refills, single, 0, 4, 3))


# Same flag loops and bit clock as hdlc_tx. The count covers the check
# bytes too. When stuffing is disabled it also covers the inserted zeros.
PACKED = """
.program packed
.side_set 1 opt
.wrap_target
    pull
    out pins, 1 side 0
    out x, 15 side 1
    set y, 5
open_flag:
    mov pins, ~null side 0
    jmp y-- open_flag side 1
    mov pins, null side 0
    nop side 1
body:
    out pins, 1 side 0
    jmp x-- body side 1
    mov pins, null side 0
    set y, 5 side 1
close_flag:
    mov pins, ~null side 0
    jmp y-- close_flag side 1
    mov pins, null side 0
    nop side 1
    mov pins, ~null
.wrap
"""


def send_hdlc(data, crc, coder, original=False):
    b = Sim()
    if crc:
        prog = hdlc.PROGS["hdlc_tx"]
        if not original:
            # Allow both versions to pack data into the high half of the
            # length word. Shortening the count changes one instruction.
            source = (EXAMPLES / "hdlc.pio").read_text()
            prog = assemble_one(source.replace("out x, 31", "out x, 15"), "hdlc_tx")
        tx = HdlcTx(b.host, 0, prog, hdlc.DATA, hdlc.CLOCK)
    else:
        if coder:
            b.host.coder_config(nrzi=False, stuff=5, idle=1)
        start(b, PACKED, out_pins=(hdlc.DATA, 1), sideset_pins=(hdlc.CLOCK,),
              out_shift=(True, True, 32), coder=(coder,), enable=False)
        drive(b, 0, {hdlc.DATA: 1, hdlc.CLOCK: 1})
        b.host.set_enabled(1)
    b.run(32)
    begin = len(b.out)
    writes = []
    put = b.host.put

    def count(sm, word):
        writes.append(word)
        put(sm, word)

    b.host.put = count
    if original:
        tx.send(data)
    else:
        body = []
        ones = 0
        payload = data if crc else data + hdlc.fcs(data)
        for byte in payload:
            for k in range(8):
                bit = byte >> k & 1
                body.append(bit)
                ones = ones + 1 if bit else 0
                if not coder and ones == 5:
                    body.append(0)
                    ones = 0
        assert len(body) <= 1 << 15
        bits = (len(body) - 1) << 1
        bits |= sum(bit << (16 + j) for j, bit in enumerate(body))
        for i in range(0, 16 + len(body), 32):
            b.host.put_blocking(0, bits >> i & 0xffffffff)
    b.run(800)
    bits = hdlc.sampled(b, begin)
    assert bits == hdlc.wire_bits(data)
    assert hdlc.frames_in(bits) == [(data, True)]
    return len(writes), len(bits) - 16  # include the count word, exclude the flags


def test_crc():
    data = bytes.fromhex("ff 7e 12 34 56 78 ab cd")
    for size, wire, count in ((8, 82, 3), (6, 66, 2)):
        payload = data[:size]
        assert send_hdlc(payload, True, True, original=True) == (3, wire)
        assert send_hdlc(payload, True, True) == (count, wire)
        assert send_hdlc(payload, False, True) == (3, wire)
    figures("CRC unit", (size, count, 3), (16, 8, 3, size, 3, count))


def test_line_coder():
    for data, wire, count in ((bytes(30), 256, 9), (b"\xff" * 30, 304, 10)):
        assert send_hdlc(data, True, True, original=True) == (9, wire)
        # Hold the check calculation on the host to isolate the coder.
        assert send_hdlc(data, False, True) == (9, wire)
        assert send_hdlc(data, False, False) == (count, wire)
    figures("Line coder", (len(data), 9, count), (9, 256, wire, count, 9))


SNAPSHOT = """
.program snapshot
    set y, 22
.wrap_target
again:
    mov osr, pins
    out x, 5
    jmp x!=y miss
    set pins, 1
    jmp again
miss:
    set pins, 0
.wrap
"""


def test_pin_comparator():
    # A five-bit computed jump. Every destination emits its answer while
    # dispatching the NEXT sample. All five pins come from a single clock.
    table = assemble_one(".program match_table\n.side_set 1\n" +
                         "".join(f"mov pc, pins side {int(i == 22)}\n" for i in range(32)))
    for mode, size in (("compare", 4), ("table", 32), ("snapshot", 7)):
        b = Sim()
        if mode == "compare":
            b.host.pin_match({7: 1, 6: 0, 5: 1, 4: 1, 3: 0})
            p = start(b, example("address_match"), in_pins=(R.VPIN_MATCH,), set_pins=(0, 1), enable=False)
        elif mode == "snapshot":
            p = start(b, SNAPSHOT, in_pins=(3,), set_pins=(0, 1), out_shift=(True, False, 32), enable=False)
        else:
            p = start(b, table, in_pins=(3,), sideset_pins=(0,), enable=False)
        drive(b, 0, {0: 0})
        b.host.set_enabled(1)
        b.run(12)
        t = len(b.out)
        samples = [value for i in range(32) for value in (i, 1)]
        for value in samples:
            b.pads_in = value << 3
            b.run(12)
        trace = b.line(0)[t:]
        assert [trace[i*12+10] for i in range(len(samples))] == [int(v == 22) for v in samples]
        assert len(p.instructions) == size
        latency = trace.index(1) - samples.index(22) * 12 + 1
        assert latency == {"compare": 5, "table": 4, "snapshot": 9}[mode]
    figures("Pin comparator", (4, 5, 32, 4), (32, 4, 32, 7, latency, 4, 5, 12))


# A plain WAIT would never return at end of frame. Count unsuccessful
# JMP PIN polls in Y instead. X still caps the number of data bits.
POLL = """
.program poll
.wrap_target
idle:
    wait 0 pin 0
    set x, 25
    set y, 7
rise:
    jmp pin got_one
    jmp y-- rise
    jmp done
got_one:
    in pins, 1 [7]
    set y, 7
    jmp pin fall
    jmp x-- rise
    jmp done
fall:
    jmp pin high
    jmp x-- got_one
    jmp done
high:
    jmp y-- fall
done:
    push noblock
    wait 1 pin 0
.wrap
"""


def test_dali_tie():
    messages = [(0x3c, 8), (0xa55a, 16), (0x123456, 24)]
    for hardware in (True, False):
        line = dali.Line()
        b = Sim(pads=lambda: line.level() << dali.PIN)
        if hardware:
            p = dali.PROGS["dali_rx"]
            DaliRx(b.host, 0, p, dali.PIN, dali.DIV)
        else:
            p = start(b, POLL, in_pins=(dali.PIN,), jmp_pin=(dali.PIN,),
                      in_shift=(False, False, 32), clkdiv=(dali.DIV,))
        line.quiet(10)
        for value, width in messages:
            dali.send(line, value, width)
        b.run(line.left() + 100)
        assert b.host.rx_level(0) == len(messages)
        assert [frame(b.host.get(0)) for _ in messages] == messages
        assert len(p.instructions) == 17


# Shift in the start bit too. It lands below the ten bits the host
# reads, saving the separate WAITs for it in both programs.
KEYBOARD = """
.program keyboard
.wrap_target
    mov isr, null
    set x, 10
rise:
    wait 1 pin 1
    wait 0 pin 1 [1]
    in pins, 1
    jmp x-- rise
.wrap
"""

# Abandoned frames leave the clock high. Only time out the falling
# edge. Both timeout and wrap return to the same reset instruction.
KEYBOARD_POLL = """
.program keyboard_poll
high:
    jmp y-- poll [2]
.wrap_target
    mov isr, null
    set x, 10
rise:
    wait 1 pin 1
    set y, 31
poll:
    jmp pin high
    in pins, 1
    jmp x-- rise
.wrap
"""


def test_watchdog():
    good = [0x1c, 0x32]
    for mode, size in (("original", 8), ("off", 8), ("poll", 8), ("compact", 6)):
        device = ps2.Ps2Device()
        b = Sim(pads=device.pads)
        if mode in ("original", "off"):
            p = example("ps2_rx")
            config = {"watchdog": (p.public["resync"], 7)} if mode == "original" else {}
            start(b, p, pc=1, in_pins=(ps2.DATA,), in_shift=(True, True, 10), **config)
        else:
            p = assemble_one(KEYBOARD if mode == "compact" else KEYBOARD_POLL)
            config = {"watchdog": (0, 7)} if mode == "compact" else {"jmp_pin": (ps2.CLOCK,)}
            start(b, p, pc=p.wrap_target, in_pins=(ps2.DATA,), in_shift=(True, True, 11), **config)
        device.idle(50)
        device.frame(0xab, bits=5)
        device.idle(400)
        for byte in good:
            device.frame(byte)
        b.run(len(device.levels) + 50)
        received = ps2.ps2_read(b)
        assert len(p.instructions) == size
        if mode == "off":
            assert not set(received).intersection(good)
        else:
            assert received == good
    figures("Stall watchdog", (6, 8), (8, 16, 24, 17, 5, 8, 8, 6))


# Keep the address and write data together. On reads only, wait for the
# host's byte. Writes can be serviced any time before the next read.
HOST_MEMORY = """
.program host_memory
idle:
    wait 0 gpio 26
    mov osr, pins
    out null, 2
    out y, 1
    jmp !y active
    wait 0 pin 1
    in pins, 1
    jmp idle
active:
    mov osr, isr
    out null, 31
    out y, 1
    push
    jmp !y read
    wait 1 pin 2
    jmp idle
read:
    pull
    mov osr, !osr
    set x, 7
send:
    wait 1 pin 1
    wait 0 pin 1
    out pindirs, 1
    jmp x-- send
    wait 1 pin 2
    mov pindirs, null
    jmp idle
"""


def test_pages():
    from mimic.drivers.sda2506 import SDA2506

    for stored in (True, False):
        b = Sim()
        b.pads_in = 5
        image = bytearray(range(128))
        if stored:
            device = SDA2506(b.host, image)
        else:
            b.host.pin_match({1: 0, 2: 1})
            start(b, HOST_MEMORY, in_pins=(0,), out_pins=(0, 1),
                  in_shift=(True, False, 32), out_shift=(True, False, 32))

        def hold(pads, clocks):
            b.pads_in = pads
            b.run(clocks)

        reads = writes = 0
        answers = []
        for address, data in [(85, None), (85, 0x33), (85, None), (27, None)]:
            read = data is None
            command = address if read else (address | 128) << 8 | data
            for k in range(8 if read else 16):
                d = 4 | (command >> k & 1)
                hold(d, 100)
                hold(d | 2, 100)
                hold(d, 100)
            hold(4 | int(read), 300)
            hold(int(read), 100)
            t = len(b.out)
            if not stored:
                request = b.host.get(0) >> 16
                reads += 1
                if request & 0x8000:
                    image[request >> 8 & 127] &= request & 255
                else:
                    b.host.put(0, image[request >> 8])
                    writes += 1
            b.run(100 - (len(b.out) - t))
            if read:
                byte = 0
                for k in range(8):
                    hold(3, 100)
                    hold(1, 200)
                    byte |= (0 if b.oe[-1] & 1 else 1) << k
                    assert not b.out[-1] & 1
                answers.append(byte)
            else:
                hold(2, 100)
                hold(0, 3200)  # shortened programming interval
            hold(5, 300)
            assert b.oe[-1] == 0
        assert answers == [85, 17, 27]
        assert (reads, writes) == ((0, 0) if stored else (4, 3))
        assert b.model.swaps == (2 if stored else 0)
        if stored:
            device.stop()
            assert device.image()[85] == 17


@pytest.mark.parametrize("ppm", [0, 100])
def test_ethernet_receiver(ppm):
    from test_ethernet_store_rx import Line, RD, bench, packet

    raw = packet(1518)
    b, cable, receiver = bench(spi=False)
    b.run(cable.send(raw, ppm=ppm) + 100)
    read = b.bus.read
    stored = []

    def count(address):
        value = read(address)
        if address == R.STORE_DATA:
            stored.append(value)
        return value

    b.bus.read = count
    assert receiver.poll_raw() == (raw, True)
    assert len(stored) == 761
    assert b"".join(w.to_bytes(2, "little") for w in stored[:-2]) == raw

    words = oversample(raw, ppm)
    assert words == 1526

    # Fixed-rate sampling gets a known length and a full preamble for
    # free. Start at the first mid-bit rise. Try every sample phase,
    # including the edge itself (the first bit is known to be one).
    successes = 0
    for delay in range(4):
        cable = Line()
        b = Sim(pads=cable.sample, mid=cable.sample)
        start(b, f"""
.program fixed
    wait 1 pin 0 [{delay}]
.wrap_target
    in pins, 1 [3]
.wrap
""", in_pins=(RD,), in_shift=(True, True, 16), host_width=(16, True))
        b.host.stream_rx(0, 0, 763)
        b.run(cable.send(raw, ppm=ppm) + 100)
        assert b.host.stream_left(rx=True) == (0, False)
        capture = b"".join(w.to_bytes(2, "little") for w in b.host.store_read(0, 763))
        bits = int.from_bytes(capture, "little")
        # A delay of four clocks starts with the second preamble bit.
        if delay == 3:
            bits = bits << 1 | 1
        body = (bits >> 64).to_bytes(len(raw) + 1, "little")[:len(raw)]
        good = zlib.crc32(body[:-4]) == int.from_bytes(body[-4:], "little")
        assert good == (body == raw)
        successes += good
    assert successes == (2 if ppm == 0 else 0)
    if ppm:
        figures("Ethernet receiver", (len(raw), len(stored), words),
                (2, 4, ppm, successes, len(raw), len(stored), 16, words, 32))


def oversample(raw, ppm):
    """Give the host the raw line. A direct-bus read costs one clock.
    Drain six of eight FIFO words per visit, with the same schedule at
    both rates. Decode only from FIFO data, never the simulated input."""
    from test_ethernet_store_rx import Line, RD

    cable = Line()
    b = Sim(pads=cable.sample, mid=cable.sample)
    start(b, """
.program scope
    wait 1 pin 0
.wrap_target
    in pins, 1
.wrap
""", in_pins=(RD,), in_shift=(True, True, 32), fifo_join=("rx",))
    cable.send(raw, ppm=ppm)
    t = len(b.out)
    samples = [1]  # WAIT saw the first rising edge
    count = (len(raw) + 8) * 8 * 4 // 32
    for i in range(0, count, 6):
        end = min(i + 6, count)
        b.run(t + 30 + 32 * end - len(b.out))
        for _ in range(i, end):
            word = b.host.get(0)
            samples.extend(word >> bit & 1 for bit in range(32))
    assert not b.bus.read(R.FDEBUG) & ((1 << R.FDEBUG_RXSTALL_LSB) | (1 << R.FDEBUG_RXUNDER_LSB))

    # Track the middle transition. The next one is about four clocks
    # away. Ignore the optional transition about two clocks away.
    bits = [1]
    edge = 0
    for _ in range((len(raw) + 8) * 8 - 1):
        edge = next(k for k in (edge + 4, edge + 3, edge + 5) if samples[k] != samples[k - 1])
        bits.append(samples[edge])
    packet = eth.as_bytes(bits)
    assert packet == b"\x55" * 7 + b"\xd5" + raw
    assert zlib.crc32(packet[8:-4]) == int.from_bytes(packet[-4:], "little")
    return count
