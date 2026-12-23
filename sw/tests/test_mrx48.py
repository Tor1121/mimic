"""A digital 10BASE-T line at a 48 MHz board clock. Receive only."""
import zlib

import pytest

from mimic import regs as R
from mimic.drivers.ethernet import Ethernet, StoreEthernet
from mimic.model import MRX_DATA, MRX_IDLE, mrx_sample
from mimic.peers_eth import Cable
from test_ethernet_rx import RD, RX, TD, TX, frame_of, receive
from test_ethernet_store_rx import RX as STORE_RX
from util import Bench

HALF = 1000 / 96   # ns


def listener(setting=True, store=False, seed=3):
    cable = Cable(sample_ns=HALF, seed=seed)
    b = Bench(pads=lambda: cable.sample() << RD, mid=lambda: cable.sample() << RD)
    if setting:
        b.host.manchester_rx_clock(48)
    driver, program = (StoreEthernet, STORE_RX) if store else (Ethernet, RX)
    rx = driver(b.host, TX, program, TD, RD, pulse_log2=None)
    rx.listen()
    return b, cable, rx


def test_clock_change_is_explicit_and_only_when_off():
    b = Bench(spi=True)
    assert b.bus.read(R.MRX_CLOCK) == 0
    with pytest.raises(ValueError):
        b.host.manchester_rx_clock(50)
    b.bus.write(R.MRX_CLOCK, 0xFFFFFFFF)
    assert b.bus.read(R.MRX_CLOCK) == 1
    b.host.manchester_rx_clock(40)
    b.host.manchester_rx_clock(48)
    b.host.coder_config(pair=RD, manchester=True)
    with pytest.raises(RuntimeError, match="disable"):
        b.host.manchester_rx_clock(40)
    assert b.bus.read(R.MRX_CLOCK) == 1
    b.host.clear()
    assert b.bus.read(R.MRX_CLOCK) == 0


def test_same_input_and_program_two_receive_settings():
    frame = frame_of(60)
    for setting in (False, True):
        b, cable, rx = listener(setting)
        cable.send(frame)
        assert receive(b, rx) == ((frame, True) if setting else None)


@pytest.mark.parametrize("spacing", range(1, 13))
def test_transition_age_in_half_clocks(spacing):
    st = (1, MRX_DATA, 1, 0, 7, 1)   # just took a rising midpoint
    for _ in range(1, spacing):
        st, event, _ = mrx_sample(st, 1, True)
        assert event is None
    st, event, _ = mrx_sample(st, 0, True)
    if spacing >= 7:
        assert event == ("bit", 0) and st[2:4] == (1, 0)
    else:
        assert event is None
        for _ in range(spacing, 12):
            st, event, _ = mrx_sample(st, 0, True)
        assert event == "end" and st[1] == MRX_IDLE


@pytest.mark.parametrize("ppm", [-1000, -100, 0, 100, 1000])
def test_independent_sender_and_sample_phase(ppm):
    for phase in range(10):
        b, cable, rx = listener(seed=100 + phase)
        frame = frame_of(60 if phase % 2 else Ethernet.RX_MAX, phase)
        # Move the first edge, not the origin of both clocks together.
        cable.send(frame, gap=9600 + 2 * HALF * phase / 10,
                   bit_ns=100 * (1 + ppm / 1e6), jitter=4, distortion=(-1)**phase * 4)
        assert receive(b, rx) == (frame, True), phase


def test_bad_fcs_then_another_frame():
    b, cable, rx = listener()
    frame = b"\xff\x00" * 30
    cable.pulse()
    cable.send(frame, crc=(zlib.crc32(frame) ^ 1).to_bytes(4, "little"))
    assert receive(b, rx) == (frame, False)
    rx.listen()
    cable.send(frame)
    assert receive(b, rx) == (frame, True)


@pytest.mark.parametrize("ppm", [-100, 100])
def test_maximum_frame_held_until_the_host_reads_it(ppm):
    b, cable, rx = listener(store=True)
    frame = frame_of(1514)
    end = cable.send(frame, bit_ns=100 * (1 + ppm / 1e6), jitter=3.5)
    b.run(int((end - cable.t) / (2 * HALF)) + 500)
    assert b.host.rx_empty(0)
    assert rx.poll() == (frame, True)
