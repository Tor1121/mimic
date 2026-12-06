"""10BASE-T sending: a frame queued along the FIFO chain goes out in one
burst at two clocks a bit, Manchester coded, with its CRC-32 from the unit."""
import zlib

import pytest

from mimic import regs as R
from mimic.asm import assemble
from mimic.drivers.ethernet import PREAMBLE, EthernetTx
from util import EXAMPLES, Bench

TD = 4                                   # TD+ on pad 4, TD- on pad 5


def bench():
    b = Bench()
    progs = assemble((EXAMPLES / "ethernet_tx.pio").read_text())
    return b, EthernetTx(b.host, progs, TD)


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
    start = next(i for i, (p, n, d) in enumerate(wave) if d and p != n)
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
