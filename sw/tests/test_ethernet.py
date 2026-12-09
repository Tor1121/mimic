"""10BASE-T sending: a frame queued along the FIFO chain goes out in one
burst at two clocks a bit, Manchester coded, with its CRC-32 from the unit."""
import zlib

import pytest

from mimic import regs as R
from mimic.asm import assemble
from mimic.drivers.ethernet import PREAMBLE, EthernetTx
from util import EXAMPLES, Bench

TD = 4                                   # TD+ on pad 4, TD- on pad 5


def bench(**how):
    b = Bench()
    progs = assemble((EXAMPLES / "ethernet_tx.pio").read_text())
    return b, EthernetTx(b.host, progs, TD, **how)


def capture(b, clocks):
    """(TD+, TD-, driven) at every clock."""
    wave = []
    for _ in range(clocks):
        b.run(1)
        pads, oe = b.model.pads_out, b.model.pads_oe
        wave.append(((pads >> TD) & 1, (pads >> (TD + 1)) & 1, (oe >> TD) & 3 == 3))
    return wave


def decode(wave):
    """The bits of the burst, two clocks each. Every bit must be two
    opposite halves on a pair that is itself opposite; then the end of
    frame: TD+ high and TD- low for six clocks."""
    start = next(i for i, (p, n, d) in enumerate(wave) if d and p != n and wave[i + 2][2])    # (not a link pulse)
    bits, i = [], start
    while True:
        (p0, n0, d0), (p1, n1, d1) = wave[i], wave[i + 1]
        if not (d0 and d1 and p0 != n0 and p1 != n1 and p0 != p1):
            break
        bits.append(p1)                  # a 1 is low, then high
        i += 2
    idle = wave[i:i + 6]
    assert all(s == (1, 0, True) for s in idle), (i - start, idle)
    assert not wave[i + 8][2], "the pair is still driven after the end of frame"
    return bits


def as_bytes(bits):
    assert len(bits) % 8 == 0, len(bits)
    return bytes(sum(b << k for k, b in enumerate(bits[i:i + 8])) for i in range(0, len(bits), 8))


def frame_of(n):
    """Destination, source, type, and payload up to n bytes in all."""
    head = bytes.fromhex("ffffffffffff 02004d696d63 0800")
    return head + bytes((7 * i + 3) & 0xFF for i in range(n - len(head)))


@pytest.mark.parametrize("n", [60, 61, 64, 100, 144])
def test_a_frame_goes_out_in_one_burst_with_its_crc(n):
    b, eth = bench()
    frame = frame_of(n)
    eth.send(frame)
    bits = decode(capture(b, 2 * (64 + 8 * n + 32) + 400))
    got = as_bytes(bits)
    assert got[:8] == bytes([0x55] * 7 + [0xD5])
    assert got[8:-4] == frame
    assert got[-4:] == zlib.crc32(frame).to_bytes(4, "little")       # the frame check sequence, as on the wire


def test_nothing_is_sent_before_the_host_says_so():
    b, eth = bench()
    for w in [62 | (478 << 16), *PREAMBLE] + [0] * 15:
        while b.host.tx_full(0):
            pass
        b.host.put(0, w)
    assert not any(d for _, _, d in capture(b, 600))
    b.host.bus.write(R.IRQ_FORCE, 1 << eth.GO)
    assert len(decode(capture(b, 1600))) == 64 + 480 + 32


def test_a_short_frame_is_padded_and_a_long_one_refused():
    b, eth = bench()
    sent = eth.send(b"\xff" * 6 + b"\x02\x00Mimc" + b"\x08\x00hello")
    assert len(sent) == 60
    got = as_bytes(decode(capture(b, 1600)))
    assert got[8:-4] == sent and got[-4:] == zlib.crc32(sent).to_bytes(4, "little")
    with pytest.raises(ValueError):
        eth.send(bytes(145))


def test_two_frames_one_after_the_other():
    b, eth = bench()
    for n in (60, 72):
        frame = eth.send(frame_of(n))
        got = as_bytes(decode(capture(b, 2 * (64 + 8 * n + 32) + 400)))
        assert got[8:-4] == frame and got[-4:] == zlib.crc32(frame).to_bytes(4, "little")


def test_frames_of_any_length_one_after_the_other():
    """A frame is queued in words of four bytes. When its length is not a
    multiple of four, the last word is only partly sent, and the rest of it
    must not be taken for the beginning of the next frame. (It was, until
    the board's demo, whose frames are 69 bytes, sent two.)"""
    b, eth = bench()
    for n in (61, 62, 63, 69, 60, 143, 64):
        frame = eth.send(frame_of(n))
        got = as_bytes(decode(capture(b, 2 * (64 + 8 * n + 32) + 400)))
        assert got[:8] == bytes([0x55] * 7 + [0xD5]), n
        assert got[8:-4] == frame and got[-4:] == zlib.crc32(frame).to_bytes(4, "little"), n


def test_how_much_fits():
    """The four machines' FIFOs as one queue: count the words it takes."""
    b, eth = bench()
    n = 0
    while True:
        for _ in range(200):
            if not b.host.tx_full(0):
                break
            b.run(8)
        else:
            break
        b.host.put(0, n)
        n += 1
        b.run(40)
    assert n == 39, n          # three machines of ten, and nine in the last: 36 words of frame, 144 bytes


# ---- link pulses -----------------------------------------------------------------

def driven(wave):
    """The stretches in which the pair is driven: (first clock, length, levels)."""
    out, i = [], 0
    while i < len(wave):
        if wave[i][2]:
            j = i
            while j < len(wave) and wave[j][2]:
                j += 1
            out.append((i, j - i, [w[:2] for w in wave[i:j]]))
            i = j
        else:
            i += 1
    return out


def test_a_link_pulse_every_13_ms_while_nothing_is_sent():
    """TD+ high and TD- low for one bit time (two clocks), then the pair is
    let go; the next one 2^18 clocks later, which at 20 MHz is 13.1 ms (the
    standard: 16 ms, give or take 8)."""
    b, eth = bench()
    wave = capture(b, 3 * (1 << 18) + 2000)
    pulses = driven(wave)
    assert len(pulses) == 3
    assert all(n == 2 and levels == [(1, 0), (1, 0)] for _, n, levels in pulses), pulses
    gaps = [b_ - a for (a, _, _), (b_, _, _) in zip(pulses, pulses[1:])]
    assert all(0.008 <= g / 20e6 <= 0.024 for g in gaps), gaps
    assert all((1 << 18) <= g <= (1 << 18) + 8 for g in gaps), gaps


def test_between_link_pulses_neither_pad_is_driven():
    """`driven` above means both pads at once. One pad left an output after
    a pulse is not that, and passed (found by planting faults in the
    program): here each pad is looked at by itself."""
    b, eth = bench()
    one = []
    for _ in range((1 << 18) + 2000):
        b.run(1)
        one.append((b.model.pads_oe >> TD) & 3)
    on = [i for i, v in enumerate(one) if v]
    assert on and on[-1] - on[0] == 1 and [one[i] for i in on] == [3, 3]     # two clocks, both pads, and nothing else


def test_no_link_pulses_when_not_wanted():
    b, eth = bench(pulse_log2=None)
    assert driven(capture(b, 5000)) == []


@pytest.mark.parametrize("when", range(900, 1100, 4))
def test_a_frame_and_a_link_pulse_do_not_collide(when):
    """Pulses every 2^10 clocks here, so that many fit: the frame is
    started at every moment around one. Pulses are whole or absent, the
    frame is whole, and the pulses go on after it."""
    b, eth = bench(pulse_log2=10)
    b.run(when)
    frame = frame_of(64)
    eth.send(frame)
    b.run(2 * (64 + 8 * 64 + 32) + 4000)
    wave = [((o >> TD) & 1, (o >> (TD + 1)) & 1, (e >> TD) & 3 == 3) for o, e in zip(b.out, b.oe)]    # every clock from the start
    bursts = driven(wave)
    frames = [x for x in bursts if x[1] > 2]
    assert len(frames) == 1
    assert all(levels == [(1, 0), (1, 0)] for _, n, levels in bursts if n <= 2), bursts
    got = as_bytes(decode(wave[frames[0][0] - 1:]))
    assert got[8:-4] == frame and got[-4:] == zlib.crc32(frame).to_bytes(4, "little")
    after = [x for x in bursts if x[0] > frames[0][0]]
    assert len(after) >= 2 and after[0][0] - (frames[0][0] + frames[0][1]) <= (1 << 10) + 8


def test_the_end_of_a_frame_to_the_clock_and_the_pair_let_go():
    """After the last bit of the CRC: TD+ high and TD- low for six clocks
    (three bit times), both low for one, and then neither pad is driven,
    for as long as nothing is sent. decode() above asks only that the six
    clocks are there and that the pair is not both driven a little later;
    a seventh clock of the pulse, or one pad left driven, passed it (found
    by planting faults in the program)."""
    b, eth = bench()
    eth.send(frame_of(60))
    seen = []
    for _ in range(2 * (64 + 8 * 60 + 32) + 400):
        b.run(1)
        pads, oe = b.model.pads_out, b.model.pads_oe
        seen.append(((pads >> TD) & 1, (pads >> (TD + 1)) & 1, (oe >> TD) & 3))
    start = next(i for i, s in enumerate(seen) if s[2] == 3 and s[0] != s[1])
    end = start + 2 * (64 + 8 * 60 + 32)                                 # preamble, frame and CRC, two clocks a bit
    assert seen[end:end + 6] == [(1, 0, 3)] * 6                          # the pulse: six clocks, no more
    assert seen[end + 6] == (0, 0, 3)                                    # both low, driven, for one clock
    assert all(s[2] == 0 for s in seen[end + 7:]), [(k, s) for k, s in enumerate(seen[end + 7:]) if s[2]][:3]
