"""10BASE-T both ways. Receiving: the chip's Manchester receiver finds the
bits of a frame on a line it samples eight times a bit, one machine takes
them, the CRC unit checks them, and the FIFO chain holds the frame for the
host. Sending goes on beside it: link pulses in the quiet, and frames
through the same queue."""
import pathlib
import random
import sys
import zlib

import pytest

from mimic import regs as R
from mimic.asm import assemble
from mimic.drivers.ethernet import Ethernet
from mimic.model import MRX_IDLE, mrx_sample
from mimic.peers_eth import Cable, wire_bits
from util import EXAMPLES, Bench

TD, RD = 4, 9                            # TD+ (TD- is the next pad), and the receive line
RX = assemble((EXAMPLES / "ethernet_rx.pio").read_text())
TX = assemble((EXAMPLES / "ethernet_tx.pio").read_text())


def bench(seed=1, **how):
    cable = Cable(seed=seed)
    b = Bench(pads=lambda: cable.sample() << RD, mid=lambda: cable.sample() << RD)
    eth = Ethernet(b.host, TX, RX, TD, RD, **how)
    eth.listen()
    return b, cable, eth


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
@pytest.mark.parametrize("n", [60, 61, 62, 63, 64, 98, 100])
def test_a_frame_arrives(n):
    b, cable, rx = bench()
    frame = frame_of(n)
    cable.send(frame)
    assert receive(b, rx) == (frame, True)


def test_frames_one_after_the_other():
    b, cable, rx = bench()
    for k, n in enumerate([60, 98, 64, 100, 60, 61]):
        frame = frame_of(n, k)
        cable.send(frame)
        assert receive(b, rx) == (frame, True), k
        rx.listen()


def test_nothing_is_reported_while_nothing_arrives():
    b, cable, rx = bench()
    for _ in range(50):
        b.run(40)
        assert rx.poll() is None
    assert b.host.rx_empty(2)


def test_asking_and_looking_at_once():
    """The host asks for the next frame and looks straight away, before the
    machine has even seen the request: there is no frame yet."""
    b, cable, rx = bench()
    cable.send(frame_of(60))
    assert receive(b, rx)[1]
    for _ in range(5):
        rx.listen()
        assert rx.poll() is None
        b.run(3)
        assert rx.poll() is None
        cable.send(frame_of(61))
        assert receive(b, rx) == (frame_of(61), True)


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
    for n in (Ethernet.RX_MAX + 1, 300, 1514):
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
    cable.send(frame_of(90, 2))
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
        frame = frame_of(Ethernet.RX_MAX, k)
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
    b.bus.write(R.CODER_CTRL, (1 << R.CODER_MANCH_LSB) | (RD << R.CODER_PAIR_LSB))  # the pad named, but not switched on
    cable.send(frame_of(60))
    assert receive(b, rx) is None
    assert b.model.mrx[1] == MRX_IDLE and not b.model.mrx_valid


def test_the_queue_is_as_long_as_the_driver_says():
    """The longest frame fills the three FIFOs and what the relays hold;
    nothing waits, so no bit is lost."""
    b, cable, rx = bench()
    cable.send(frame_of(Ethernet.RX_MAX))
    while cable.busy():
        b.run(16)
    b.run(200)
    assert not b.host.bus.read(R.FDEBUG) >> R.FDEBUG_RXSTALL_LSB & 1      # machine 0 never waited to push
    assert rx.poll() == (frame_of(Ethernet.RX_MAX), True)


def test_the_crc_is_the_one_ethernet_uses():
    frame = frame_of(60)
    assert zlib.crc32(frame + zlib.crc32(frame).to_bytes(4, "little")) == 0x2144DF1C    # the well-known residue


# ------------------------------------------------------- sending beside it
def td(b):
    """(TD+, TD-, driven) now."""
    pads, oe = b.model.pads_out, b.model.pads_oe
    return (pads >> TD) & 1, (pads >> (TD + 1)) & 1, (oe >> TD) & 3 == 3


def pair(b, since=0):
    """(TD+, TD-, driven) at every clock the bench has seen."""
    return [((o >> TD) & 1, (o >> (TD + 1)) & 1, (e >> TD) & 3 == 3)
            for o, e in zip(b.out[since:], b.oe[since:])]


def bursts(wave):
    """The stretches in which the pair is driven: (start, [(TD+, TD-)])."""
    out, i = [], 0
    while i < len(wave):
        if wave[i][2]:
            j = i
            while j < len(wave) and wave[j][2]:
                j += 1
            out.append((i, [w[:2] for w in wave[i:j]]))
            i = j
        else:
            i += 1
    return out


def frame_in(burst):
    """The bytes of a burst that is a frame: four clocks a bit, two opposite
    halves on a pair that is itself opposite, then TD+ high for three bit
    times. (Before the first bit the pair is driven low and low for a tick:
    no voltage across it.)"""
    assert burst[:2] == [(0, 0)] * 2
    bits, i = [], 2
    while i + 4 <= len(burst):
        a, b_, c, d = burst[i:i + 4]
        if not (a == b_ and c == d and a[0] != a[1] and c[0] != c[1] and a[0] != c[0]):
            break
        bits.append(c[0])                # a 1 is low, then high
        i += 4
    assert burst[i:] == [(1, 0)] * 12 + [(0, 0)] * 2, (i, burst[i:])     # ... and low and low before it lets go
    assert len(bits) % 8 == 0
    return bytes(sum(v << k for k, v in enumerate(bits[j:j + 8])) for j in range(0, len(bits), 8))


def test_link_pulses_while_listening_and_while_a_frame_arrives():
    """Without them the other end takes the link for dead. They come from
    machine 3 whatever machine 0 is doing: TD+ high for one bit time (four
    clocks), every 2**10 ticks here (2**18 on a cable: 13 ms)."""
    b, cable, eth = bench(pulse_log2=10)
    since = len(b.out)
    b.run(5000)
    frame = frame_of(98)
    end = cable.send(frame)
    while cable.t < end + 3000:
        b.run(1)
    assert eth.poll() == (frame, True)
    eth.listen()
    b.run(5000)
    got = bursts(pair(b, since))
    assert len(got) >= 6 and all(lv == [(1, 0)] * 4 for _, lv in got), got[:3]
    gaps = {b_ - a for (a, _), (b_, _) in zip(got, got[1:])}
    assert max(gaps) - min(gaps) <= 2 and 2050 <= min(gaps) <= 2070, gaps        # 1,024 ticks of two clocks, and the pulse


@pytest.mark.parametrize("n", [20, 60, 61, 98, 104])
def test_a_frame_is_sent_between_two_that_arrive(n):
    b, cable, eth = bench(pulse_log2=None)
    first, second = frame_of(64, 1), frame_of(98, 2)
    cable.send(first)
    assert receive(b, eth) == (first, True)
    since = len(b.out)
    sent = eth.send(frame_of(n, 3))
    assert sent == frame_of(n, 3) + bytes(max(0, 60 - n))
    for _ in range(400):
        b.run(8)
        if eth.sent():
            break
    assert eth.sent()
    (start, burst), = bursts(pair(b, since))
    got = frame_in(burst)
    assert got[:8] == bytes([0x55] * 7 + [0xD5]) and got[8:-4] == sent
    assert got[-4:] == zlib.crc32(sent).to_bytes(4, "little")
    eth.listen()
    cable.send(second)
    assert receive(b, eth) == (second, True)


def test_a_frame_too_long_to_send_is_refused():
    b, cable, eth = bench()
    with pytest.raises(ValueError):
        eth.send(bytes(105))


def test_sending_while_listening_gives_up_the_listening():
    """The queue is one, for both directions. A frame that is arriving when
    the host decides to send is lost; ours goes out whole, and the next one
    arrives."""
    for when in (0, 300, 1500, 3000, 4300):
        b, cable, eth = bench(pulse_log2=None)
        cable.send(frame_of(98, 1), gap=1000)
        b.run(when)                                     # before it, in its preamble, in its middle, at its end
        since = len(b.out)
        sent = eth.send(frame_of(70, 2))
        for _ in range(400):
            b.run(8)
            if eth.sent():
                break
        (start, burst), = bursts(pair(b, since))
        assert frame_in(burst)[8:-4] == sent, when
        while cable.busy():
            b.run(16)
        assert eth.sent()
        eth.listen()
        assert eth.poll() is None
        cable.send(frame_of(64, 3))
        assert receive(b, eth) == (frame_of(64, 3), True), when


def test_a_frame_that_arrives_while_we_send_goes_by():
    b, cable, eth = bench(pulse_log2=None)
    since = len(b.out)
    cable.send(frame_of(98, 1), gap=2000)
    sent = eth.send(frame_of(104, 2))
    for _ in range(600):
        b.run(8)
        if eth.sent() and not cable.busy():
            break
    (start, burst), = bursts(pair(b, since))
    assert frame_in(burst)[8:-4] == sent
    eth.listen()
    b.run(300)
    assert eth.poll() is None
    cable.send(frame_of(64, 3))
    assert receive(b, eth) == (frame_of(64, 3), True)


def test_listening_again_before_our_frame_has_gone():
    """send() returns a little before the frame's end, and listen() may
    follow at once: a frame that arrives 9.6 microseconds after ours (the
    standard's smallest gap) is received."""
    b, cable, eth = bench(pulse_log2=None)
    since = len(b.out)
    sent = eth.send(frame_of(104, 1))
    eth.listen()
    assert not eth.sent()                               # ours is still going out
    while not eth.sent():
        b.run(1)
    cable.send(frame_of(98, 2), gap=9600 - 300)         # (sent() is true 300 ns after the last bit: the end of frame)
    assert receive(b, eth) == (frame_of(98, 2), True)
    (start, burst), = bursts(pair(b, since))
    assert frame_in(burst)[8:-4] == sent


def test_two_chips_talk():
    """One chip's TD+ is the other's receive line, both ways, and both run
    from one clock. A frame goes there, an answer comes back."""
    chips = []
    for k in (0, 1):
        b = Bench(pads=lambda k=k: td(chips[1 - k][0])[0] << RD if len(chips) == 2 else 0)
        chips.append((b, Ethernet(b.host, TX, RX, TD, RD, pulse_log2=11)))
    (a, eth_a), (b, eth_b) = chips
    for me, other in ((a, b), (b, a)):                  # one clock for both: whenever one steps, so does the other
        def step(bus, inner=me.model_bus._step, other=other):
            got = inner(bus)
            other.model.step(other.model_bus.pads(), None)
            return got
        me.model_bus._step = step

    def bring(eth_from, eth_to, frame):
        eth_to.listen()
        sent = eth_from.send(frame)
        for _ in range(3000):
            a.run(8)
            got = eth_to.poll()
            if got is not None:
                break
        assert got == (sent, True)
        assert eth_from.sent()
    a.run(6000)                                         # link pulses both ways, and nothing taken for a frame
    for k in range(3):
        bring(eth_a, eth_b, frame_of(60 + 20 * k, k))
        bring(eth_b, eth_a, frame_of(100 - 10 * k, k))
