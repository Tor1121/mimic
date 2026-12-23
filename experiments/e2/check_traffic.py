# SPDX-License-Identifier: Apache-2.0
"""Stress the staged command with different stuffing, token errors and late ACKs."""
from binascii import crc32
from random import Random
import pytest

from check_forward import ACK, DM, DP, HALF, PAIR, RD, TX, expected, symbols
from check_image import IMAGE
from check_live import edges, usb
from mimic.drivers import e2_command
from mimic.sim import Sim

PATTERNS = (bytes(64), b"\xff"*64, b"\x7e"*64, b"\x80"*64, b"\x55\xaa"*32, bytes(range(64)))
FAULTS = ("wrong_address", "wrong_endpoint", "token_crc", "data1", "usb_crc",
          "usb_payload", "short", "long", "eth_fcs", "eth_payload", "no_usb", "no_eth")


def challenge(offset, seed, fault=None):
    rng = Random(seed*1024 + offset)
    payload = PATTERNS[seed] if seed < len(PATTERNS) else rng.randbytes(64)
    if fault == "short":
        payload = payload[:-1]
    elif fault == "long":
        payload += b"Z"
    token = usb.token("OUT", 45 if fault == "wrong_address" else 44,
                      2 if fault == "wrong_endpoint" else 1)
    bits = usb.data("DATA1" if fault == "data1" else "DATA0", payload)
    if fault == "token_crc":
        token[-1] ^= 1
    if fault == "usb_crc":
        bits[-5] ^= 1
    if fault == "usb_payload":
        bits[8 + seed] ^= 1
    wave = [v << DM for v in symbols(token) + [2]*3 + symbols(bits) for _ in range(4)]
    if fault == "no_usb":
        wave = []

    body = rng.randbytes(64)
    frame = bytearray(body + crc32(body).to_bytes(4, "little"))
    if fault == "eth_fcs":
        frame[-1] ^= 1
    if fault == "eth_payload":
        frame[32] ^= 1
    transitions = []
    if fault != "no_eth":
        for ns, level in edges(frame, start=504.7, ppm=100 if seed % 2 else -100, jitter=5, seed=offset+seed):
            ps = round(ns*1000)
            transitions.append((ps + (ps % HALF == 0), level))
    events = iter(transitions)
    event = next(events, None)
    now = level = 0
    start = None

    def line():
        nonlocal event, now, level
        if start is None:
            return 0
        while event and event[0] <= now:
            _, level = event
            event = next(events, None)
        now += HALF
        return level << RD

    def pads():
        at = len(sim.oe) - start - offset if start is not None else -1
        return line() | (wave[at] if 0 <= at < len(wave) else 1 << DP)

    sim = Sim(pads=pads, mid=line)
    e2_command.arm(sim.host, IMAGE)
    sim.run(24)
    start = len(sim.oe)
    original = sim.model_bus._step

    def idle(bus):
        assert bus is None
        return original(bus)

    sim.model_bus._step = idle
    sim.run(9000)
    sim.model_bus._step = original
    assert now == 9000 * HALF * 2 and not event
    levels = sim.wave(TX)[start:]
    drive = [(i, v >> DM & 3) for i, (v, e) in enumerate(zip(sim.out[start:], sim.oe[start:])) if e]
    assert all(e in (0, PAIR) for e in sim.oe[start:])
    start = None
    good_eth = fault not in ("eth_fcs", "eth_payload", "no_eth")
    good_usb = fault is None or not good_eth
    assert e2_command.accepted_frame(sim.host) == (frame if good_eth else None)
    ack = list(enumerate([2] + [x for x in ACK for _ in range(4)], offset + len(wave) + 3))
    assert drive == (ack if good_usb else [])
    first = None
    if good_usb and good_eth:
        first = levels.index(0)
        assert first > max(ack[-1][0], transitions[-1][0] // (2*HALF))
        reference = [1]*9000
        for i, byte in enumerate(payload):
            k = first + i*81 + 2*(i//4)
            reference[k:k+80] = expected([byte])
        assert levels == reference
        assert sim.host.tx_level(3) == sim.host.rx_level(2) == 0
    else:
        assert all(levels)
    print(offset, seed, fault, len(symbols(bits)), len(drive), first)


@pytest.mark.parametrize("offset", [25, 333, 506])
@pytest.mark.parametrize("seed", range(16))
def test_payloads(offset, seed):
    challenge(offset, seed)


@pytest.mark.parametrize("fault", FAULTS)
def test_reject(fault):
    challenge(333, 8, fault)
