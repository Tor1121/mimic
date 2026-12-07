"""10BASE-T receiving: the chip's Manchester receiver finds the bits of a
frame on a line it samples eight times a bit, one machine takes them, the
CRC unit checks them, and the FIFO chain holds the frame for the host."""
import pathlib
import random
import sys
import zlib

import pytest

from mimic import regs as R
from mimic.asm import assemble
from mimic.drivers.ethernet import EthernetRx
from mimic.model import MRX_IDLE, mrx_sample
from mimic.peers_eth import Cable, wire_bits
from util import EXAMPLES, Bench

RD = 9                                   # the receive line's pad
PROGS = assemble((EXAMPLES / "ethernet_rx.pio").read_text())
RELAY = assemble((EXAMPLES / "ethernet_tx.pio").read_text())["relay"]


def bench(seed=1):
    cable = Cable(seed=seed)
    b = Bench(pads=lambda: cable.sample() << RD, mid=lambda: cable.sample() << RD)
    return b, cable, EthernetRx(b.host, PROGS, RELAY, RD)


def receive(b, rx, clocks=6000):
    """Wait for a frame as a host would: look now and then."""
    for _ in range(clocks // 8):
        b.run(8)
        got = rx.poll()
        if got is not None:
            return got
    return None


def frame_of(n, seed=0):
    rng = random.Random(1000 * n + seed)
    return bytes(rng.randrange(256) for _ in range(n))


# ---------------------------------------------------------------- the decoder
def decode(samples):
    """Frames found by the decoder alone in a list of samples."""
    st, frames, bits = (0, MRX_IDLE, 0, 0, 0, 0), [], None
    for x in samples:
        st, what, _ = mrx_sample(st, x)
        if what == "start":
            bits = []
        elif what == "end":
            frames.append(bits)
            bits = None
        elif what:
            bits.append(what[1])
    return frames


def test_the_decoder_is_the_one_that_was_tried_against_a_bad_line():
    """verif/ethrx/study.py is where the numbers in docs/eth-rx-notes.md come
    from. The chip's decoder must give what the study's gives, sample for
    sample, on lines good and bad."""
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "verif" / "ethrx"))
    import study
    rng = random.Random(5)
    for k in range(60):
        frame = frame_of(rng.choice([20, 64, 102]), k)
        edges, _ = study.line(frame, rng, jitter=rng.choice([0, 6, 12, 20]), dcd=rng.choice([0, 8, 16]))
        samples = study.sample(edges, rng, 12.5)
        ref = study.Rx(8, 1)
        for x in samples:
            ref.clock(x)
        assert decode(samples) == ref.frames, k


def test_no_two_bits_in_one_clock():
    """The block steps its decoder twice a clock and can hand over one bit a
    clock: on no line, however bad, may both samples of a clock give a bit."""
    rng = random.Random(9)
    for k in range(300):
        st, last = (0, MRX_IDLE, 0, 0, 0, 0), -9
        level = 0
        for i in range(4000):
            if rng.random() < rng.choice([0.05, 0.2, 0.5]):
                level ^= 1
            st, what, _ = mrx_sample(st, level)
            if isinstance(what, tuple):
                assert i - last >= 6, (k, i, last)
                last = i


# ------------------------------------------------------------- whole frames
@pytest.mark.parametrize("n", [60, 61, 62, 63, 64, 98, 127])
def test_a_frame_arrives(n):
    b, cable, rx = bench()
    frame = frame_of(n)
    cable.send(frame)
    assert receive(b, rx) == (frame, True)


def test_frames_one_after_the_other():
    b, cable, rx = bench()
    for k, n in enumerate([60, 98, 64, 127, 60, 61]):
        frame = frame_of(n, k)
        cable.send(frame)
        assert receive(b, rx) == (frame, True), k
        rx.listen()


def test_nothing_is_reported_while_nothing_arrives():
    b, cable, rx = bench()
    for _ in range(50):
        b.run(40)
        assert rx.poll() is None
    assert b.model.fifo[3].rx_level == 0


def test_a_frame_with_a_wrong_crc_is_given_as_bad():
    b, cable, rx = bench()
    frame = frame_of(80)
    cable.send(frame, crc=b"\x12\x34\x56\x78")
    assert receive(b, rx) == (frame, False)
    rx.listen()
    cable.send(frame)
    assert receive(b, rx) == (frame, True)


def test_one_wrong_bit_anywhere_is_caught():
    rng = random.Random(3)
    for k in range(12):
        b, cable, rx = bench(seed=k)
        frame = frame_of(64, k)
        bits = wire_bits(frame)
        bits[64 + rng.randrange(len(bits) - 64)] ^= 1
        cable.send(None, bits=bits)
        got = receive(b, rx)
        assert got is not None and got[1] is False, k


def test_a_frame_too_long_is_given_as_bad_and_the_next_one_arrives():
    b, cable, rx = bench()
    for n in (EthernetRx.MAX + 1, 300, 1514):
        cable.send(frame_of(n))
        frame, good = receive(b, rx, clocks=60000)
        assert not good and frame == frame_of(n)[:len(frame)]
        rx.listen()
        cable.send(frame_of(70, n))
        assert receive(b, rx) == (frame_of(70, n), True)
        rx.listen()


def test_a_frame_cut_short_is_given_as_bad():
    b, cable, rx = bench()
    cable.send(None, bits=wire_bits(frame_of(64))[:64 + 203])       # 203 bits of it: not a whole byte
    frame, good = receive(b, rx)
    assert not good and frame == frame_of(64)[:len(frame)]


def test_link_pulses_and_noise_between_frames_are_nothing():
    b, cable, rx = bench()
    for k in range(4):
        for _ in range(3):
            cable.pulse(gap=3000)
        cable.send(None, bits=[1, 0, 1, 0, 1, 1, 0, 1, 0, 0], gap=2000)     # too short a preamble to be a frame
        cable.send(None, bits=[1, 0] * 5 + [0, 0, 1], gap=2000)             # alternating bits that end in 0 0
        frame = frame_of(60 + k, k)
        cable.send(frame, gap=3000)
        assert receive(b, rx, clocks=20000) == (frame, True), k
        rx.listen()


def test_a_short_preamble_is_enough():
    """A hub or a switch may eat some of the preamble. Six alternating bits
    and the two 1s are all the receiver asks for."""
    b, cable, rx = bench()
    frame = frame_of(60)
    cable.send(None, bits=[1, 0, 1, 0, 1, 0, 1, 1] + wire_bits(frame)[64:])
    assert receive(b, rx) == (frame, True)


def test_one_frame_at_a_time():
    """A frame that arrives before the host has asked for the next one is
    not taken, whole or in part."""
    b, cable, rx = bench()
    first, second, third = frame_of(60, 1), frame_of(90, 2), frame_of(64, 3)
    cable.send(first)
    cable.send(second)
    while cable.busy():
        b.run(16)
    assert receive(b, rx) == (first, True)
    rx.listen()
    b.run(200)
    assert rx.poll() is None
    cable.send(third)
    assert receive(b, rx) == (third, True)


def test_asked_for_in_the_middle_of_a_frame():
    """The host says "the next one" while a frame is going by: what is left
    of that frame comes as a bad frame, and the one after it is good."""
    b, cable, rx = bench()
    cable.send(frame_of(60, 1))
    assert receive(b, rx)[1]
    cable.send(frame_of(100, 2))
    b.run(int((9600 + 400 * 100) / 25))                 # well into it
    rx.listen()
    frame, good = receive(b, rx)
    assert not good
    rx.listen()
    cable.send(frame_of(64, 3))
    assert receive(b, rx) == (frame_of(64, 3), True)


# ------------------------------------------------------------ a line less than perfect
@pytest.mark.parametrize("jitter,distortion", [(0, 0), (4, 0), (8, 0), (4, 8), (8, 8), (10, 4)])
def test_edges_out_of_place(jitter, distortion):
    """Every edge up to `jitter` ns early or late at random, and rising
    edges late against falling ones by `distortion` ns. The standard lets a
    receiver see edges about 13 ns out of place in all."""
    for k in range(25):
        b, cable, rx = bench(seed=100 + k)
        frame = frame_of(98, k)
        cable.send(frame, jitter=jitter, distortion=distortion)
        assert receive(b, rx) == (frame, True), k


@pytest.mark.parametrize("ppm", [-1000, -100, 100, 1000])
def test_the_senders_clock_is_not_ours(ppm):
    """The standard allows 100 parts per million; ten times that is followed
    over the longest frame the queue holds."""
    for k in range(10):
        b, cable, rx = bench(seed=200 + k)
        frame = frame_of(EthernetRx.MAX, k)
        cable.send(frame, bit_ns=100 * (1 + ppm * 1e-6), jitter=4, distortion=4)
        assert receive(b, rx) == (frame, True), k


def test_any_phase_of_our_clock_against_the_line():
    for k in range(40):
        b, cable, rx = bench(seed=300 + k)
        cable.t = 12.5 * k / 40
        frame = frame_of(60, k)
        cable.send(frame)
        assert receive(b, rx) == (frame, True), k


# ---------------------------------------------------------------- the pieces
def test_pin_27_is_up_from_the_start_of_a_frame_to_its_end():
    b, cable, rx = bench()
    end = cable.send(frame_of(60))
    seen = []
    while cable.t < end + 2000:
        b.run(1)
        seen.append((b.bus.model.pin_vector(0) >> R.VPIN_LINE) & 1)
    first = seen.index(1)
    length = seen[first:].index(0)
    assert sum(seen) == length                                      # up once
    assert abs(length - (8 * 64 * 4)) <= 12                         # for the frame and its CRC, at four clocks a bit


def test_the_receiver_is_off_without_the_setting():
    b, cable, rx = bench()
    b.host.coder_config(nrzi=False, stuff=0, idle=0, manchester=True)           # no pad named
    cable.send(frame_of(60))
    assert receive(b, rx) is None
    assert b.model.mrx[1] == MRX_IDLE and not b.model.mrx_valid


def test_the_queue_is_as_long_as_the_driver_says():
    """The longest frame fills the four FIFOs and what the relays hold;
    nothing waits, so no bit is lost."""
    b, cable, rx = bench()
    cable.send(frame_of(EthernetRx.MAX))
    while cable.busy():
        b.run(16)
    b.run(200)
    assert not b.host.bus.read(R.FDEBUG) >> R.FDEBUG_RXSTALL_LSB & 1      # machine 0 never waited to push
    assert rx.poll() == (frame_of(EthernetRx.MAX), True)


def test_the_crc_is_the_one_ethernet_uses():
    frame = frame_of(60)
    assert zlib.crc32(frame + zlib.crc32(frame).to_bytes(4, "little")) == 0x2144DF1C    # the well-known residue
