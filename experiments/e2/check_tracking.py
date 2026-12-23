# SPDX-License-Identifier: Apache-2.0
"""A page swap and edge tracking during the same two-input job."""
from copy import deepcopy
from fractions import Fraction
from random import Random
import os

import pytest

from check_forward import ACK, DM, DP, HALF, PAIR, RD, TX, expected, stimulus, symbols
from check_image import IMAGE
from check_live import edges, usb
from check_traffic import FAULTS, PATTERNS
from mimic import isa, regs
from mimic.drivers import e2_command
from mimic.host import Host
from mimic.sim import Sim

SINGLE = os.getenv("E2_PRIMARY_ONLY", "0") == "1"


class Primary(Host):
    """Use only zero writes to the route, checked on E1 and on E2."""

    def crc_route(self, mask):
        assert mask == 4
        super().crc_route(0)


def configure(sim):
    assert {k: len(v.instructions) for k, v in IMAGE.items()} == dict(
        gate68=29, strobe=1, receive=30, out_match=30, forward=27)
    image = deepcopy(IMAGE)
    if SINGLE:
        # SM2 reads the available primary OK at pin 24, relative to input 2.
        # All counters, control flow, profiles and the page stay identical.
        code = image["receive"].instructions
        assert code[25] & 0xff == isa.encode_out(isa.OUT_NULL, 26) & 0xff
        code[25] -= 4
    host = (Primary if SINGLE else Host)(sim.bus)
    e2_command.arm(host, image)
    assert not sim.model.swaps
    assert sim.model.mem[192:224] == image["forward"].instructions + [0]*5
    assert sim.model.core.crc_route == (0 if SINGLE else 4)


def command(offset, *, fault="clean", length=68, seed=None, ppm=0, phase=1):
    wire_error = "eth" if fault == "eth_payload" else fault
    frame, payload, raw = stimulus(offset, wire_error, length)
    if seed is not None:
        payload = PATTERNS[seed] if seed < len(PATTERNS) else Random(seed*1024+offset).randbytes(64)
        if fault == "long":
            payload += b"Z"
        elif fault == "short":
            payload = payload[:-1]
        token = usb.token("OUT", 45 if fault == "wrong_address" else 44,
                          2 if fault == "wrong_endpoint" else 1)
        packet = usb.data("DATA1" if fault == "data1" else "DATA0", payload)
        if fault == "token_crc":
            token[-1] ^= 1
        if fault == "usb_crc":
            packet[-5] ^= 1
        if fault == "usb_payload":
            packet[8+seed] ^= 1
        raw = [v << DM for v in symbols(token) + [2]*3 + symbols(packet) for _ in range(4)]
        if fault == "no_usb":
            raw = []
    incoming = raw[::4]
    assert [v for v in incoming for _ in range(4)] == raw
    if fault == "eth_fcs":
        bad = bytearray(frame.rx)
        bad[-1] ^= 1
        frame.events = []
        for ns, v in edges(bad, start=504.7, ppm=frame.case.ethernet_ppm, jitter=frame.case.jitter, seed=172):
            when = round(ns*1000)
            frame.events.append((when + (when % HALF == 0), v))
    events = iter([] if fault == "no_eth" else frame.events)
    current = next(events, None)
    now = level = 0
    running = False

    def pins():
        nonlocal current, now, level
        if not running:
            return 0
        while current and current[0] <= now*HALF:
            _, level = current
            current = next(events, None)
        units = (now - 2*offset)*16 - phase
        index, rem = divmod(units * (1000000 + ppm), 128000000)
        assert rem
        now += 1
        return level << RD | (incoming[index] if 0 <= index < len(incoming) else 1 << DP)

    sim = Sim(pads=pins, mid=pins)
    configure(sim)
    sim.run(24)
    base = len(sim.oe)
    running = True
    step = sim.model_bus._step

    def idle(bus):
        assert bus is None
        return step(bus)

    sim.model_bus._step = idle
    silent = frame.rx_end + 6000
    sim.run(silent)
    sim.model_bus._step = step
    running = False
    assert now == 2*silent and current is None
    valid_token = fault not in ("wrong_address", "wrong_endpoint", "token_crc", "no_usb")
    assert sim.model.swaps == int(valid_token)
    assert all(e in (0, PAIR) for e in sim.oe[base:])
    drive = [(i, v >> DM & 3) for i, (v, e) in enumerate(zip(sim.out[base:], sim.oe[base:])) if e]
    data = sim.wave(TX)[base:]
    frame_out = e2_command.accepted_frame(sim.host)
    eth = frame_out is not None
    if eth:
        assert frame_out == frame.rx
    first = -1
    if drive:
        first = drive[0][0]
        assert drive == list(enumerate([2]+[v for v in ACK for _ in range(4)], first))
        end = offset + Fraction(phase, 32) + Fraction((len(raw)-4)*1000000, 1000000+ppm)
        assert 8 <= first + Fraction(3, 2) - end <= 26
    if SINGLE:
        assert fault == "clean" and length == 68 and seed is None
        assert not (eth and drive)
    else:
        bad_frame = fault in ("eth", "eth_fcs", "eth_payload", "no_eth")
        assert eth == (length == 68 and not bad_frame and fault != "both")
        assert bool(drive) == (fault == "clean" or bad_frame)
    sent = -1
    if eth and drive:
        sent = data.index(0)
        assert sent == max(2966, first+80)
        reference = [1]*silent
        for i, value in enumerate(payload):
            at = sent + i*81 + 2*(i//4)
            reference[at:at+80] = expected([value])
        assert data == reference
        assert sim.host.tx_level(3) == sim.host.rx_level(2) == 0
    else:
        assert all(data)
    print("TRACK", offset, fault, length, seed, ppm, phase, silent, int(eth), first, sent, flush=True)


@pytest.mark.parametrize("offset", [25, 113, 114, 333, 506])
def test_compare(offset):
    command(offset)


@pytest.mark.parametrize("offset", [25, 333, 506])
@pytest.mark.parametrize("length", [64, 67, 69, 1518])
def test_length(length, offset):
    command(offset, length=length)


@pytest.mark.parametrize("fault", ["eth", "usb", "both"])
def test_broken(fault):
    command(333, fault=fault)


@pytest.mark.parametrize("offset", [25, 333, 506])
@pytest.mark.parametrize("seed", range(16))
@pytest.mark.parametrize("ppm", [-2500, 0, 2500])
def test_stuffing(ppm, seed, offset):
    command(offset, ppm=ppm, seed=seed, phase=2*seed+1)


@pytest.mark.parametrize("fault", FAULTS)
@pytest.mark.parametrize("ppm", [-2500, 0, 2500])
def test_invalid(ppm, fault):
    command(333, seed=8, ppm=ppm, phase=23, fault=fault)
