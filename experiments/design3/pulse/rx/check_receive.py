# SPDX-License-Identifier: Apache-2.0
"""Run the receiver with full digital traces. Use pytest -p recorder for RTL."""
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest

from mimic.store import MimicStore, StoreBus, StoreHost
from pulse_rx import (CRC_DONE, CRC_ERROR, FLAGS, FRAMING_ERROR, TABLE, WIDTH_ERROR,
                      arm, read)
from stimulus import (FLAG, HIGH, TABLE_SHA256, checksum, contribution, controls,
                      stuff, table_hash, wave)

CENTRE = (1024,) * 8
BOUNDS = (1, 2046, 31, 32, 63, 64, 511, 1023)
INPUTS = os.environ.get("PULSE_RX_INPUTS")
RESULTS = os.environ.get("PULSE_RX_RESULTS")


def receive(name, samples):
    """Each byte goes straight into pad 0 for one clock. No bus accesses."""
    assert samples and samples[0] == samples[-1] == 1 and max(samples) <= 1
    chip = MimicStore()
    bus = StoreBus(chip, pads=lambda: 1)
    host = StoreHost(bus)
    arm(host)
    setup = chip.cycle
    driven = chip.pads_oe
    for level in samples:
        chip.step(level)
        driven |= chip.pads_oe
    assert not driven
    assert chip.cycle == setup + len(samples)
    result = read(host)
    result.update(name=name, sha256=sha256(samples).hexdigest(),
                  samples=len(samples), setup=setup, clocks=chip.cycle)
    print(json.dumps(result, sort_keys=True))
    if RESULTS:
        path = Path(RESULTS) / (name + ".json")
        path.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")
    return result


def check_frame(result, payload, wire_crc, channels=None):
    """Check the host's answer against bytes and independently computed check."""
    assert result["complete"]
    assert result["body"] == payload.hex()
    assert result["model_id"] == payload[0]
    if channels is not None:
        assert result["channels"] == list(channels)
    assert result["wire_crc"] == wire_crc
    error = checksum(payload) ^ wire_crc
    assert result["accepted"] == (error == 0)
    assert result["irq"] == FLAGS | CRC_DONE | (CRC_ERROR if error else 0)
    assert result["residue"] == error
    # SM2's blocking PULL waits for the SRAM reply. No other debug flag.
    assert result["debug"] == 1 << 26


def test_reference():
    assert table_hash(TABLE) == TABLE_SHA256
    assert tuple(map(contribution, range(256))) == TABLE
    assert controls(55).hex() == "37000000044000044000044000044000"
    assert [(i, checksum(controls(i))) for i in (55, 22, 62)] == [
        (55, 0xBCA9), (22, 0x2578), (62, 0xBDDF)]
    assert checksum(bytes.fromhex("fedcba9876543210"*2)) == 0x58E5


def test_sample_windows():
    # Check the derived timing inequalities, independently of simulation.
    # d is the delay from a falling edge to the next sample. Require that
    # the sampler can observe every following edge at the first such tick.
    for quantum in range(374, 401):
        for bit in (0, 1):
            for d in range(16):
                low = ((1+bit)*quantum - d + 15) // 16
                period = ((2+bit)*quantum - d + 15) // 16
                assert 22 + 24*bit <= low <= 27 + 24*bit
                assert 46 + 24*bit <= period <= 51 + 24*bit


@pytest.mark.parametrize("name,model_id,channels,lead,delta,flip", [
    ("centre", 55, CENTRE, 128, 0, 0),
    ("last-stuff", 62, CENTRE, 19373, 0, 0),
    ("limits-slow", 63, BOUNDS, 119, 16, 0),
    ("limits-fast", 1, BOUNDS[::-1], 241, -10, 0),
    ("crc-high", 22, CENTRE, 150, 0, 0x8000),
    ("crc-low", 63, BOUNDS, 200, 0, 1),
])
def test_generated(name, model_id, channels, lead, delta, flip):
    body = controls(model_id, channels)
    crc = checksum(body) ^ flip
    data, insertions = stuff(body + crc.to_bytes(2, "big"))
    if name == "last-stuff":
        assert insertions == [7, len(data)-1]
    samples = wave(FLAG + data + FLAG, lead=lead, delta=delta)
    check_frame(receive(name, samples), body, crc, channels)


@pytest.mark.parametrize("name", [
    "idle", "first-flag", "bad-stuff", "bad-width", "gap", "stuck-high",
    "last-flag", "missing-last-stuff",
])
def test_incomplete(name):
    body = controls(62)
    data, positions = stuff(body + checksum(body).to_bytes(2, "big"))
    expect = FRAMING_ERROR
    if name == "idle":
        samples = HIGH * 8192
        expect = 0
    elif name == "first-flag":
        samples = wave("11111110")
    elif name == "bad-stuff":
        samples = wave(FLAG + data[:positions[0]] + "1")
    elif name == "bad-width":
        samples = wave(FLAG, damage=(0, 192, 0))  # 12 µs low
        expect = WIDTH_ERROR
    elif name == "gap":
        samples = wave(FLAG, damage=(2, 0, 384))  # 16 µs high
        expect = WIDTH_ERROR
    elif name == "stuck-high":
        samples = wave(FLAG + data[:30])
        expect = WIDTH_ERROR
    elif name == "last-flag":
        samples = wave(FLAG + data + "01110110")
    else:
        assert data[-1] == "0" and positions[-1] == len(data)-1
        samples = wave(FLAG + data[:-1] + FLAG)
    result = receive(name, samples)
    assert not result["complete"] and not result["accepted"]
    if expect:
        assert result["irq"] & expect
    else:
        assert result["irq"] == 0 and not result["words"]
    assert not result["irq"] & FLAGS


@pytest.mark.skipif(not INPUTS, reason="Supply unedited transmitter recordings via PULSE_RX_INPUTS")
@pytest.mark.parametrize("model_id", [62, 55, 22])
@pytest.mark.parametrize("bad", [False, True])
def test_transmission(model_id, bad):
    base = str(model_id) + ("-bad" if bad else "")
    samples = (Path(INPUTS) / (base + ".bin")).read_bytes()
    manifest = json.loads((Path(INPUTS) / (base + ".json")).read_text())
    assert manifest["wire"] == sha256(samples).hexdigest()
    assert manifest["rate"] == 48_000_000
    sent = controls(model_id)
    assert sent.hex() == manifest["source"]
    received = bytes.fromhex("fedcba9876543210" * 2) if bad else sent
    check_frame(receive("tx-" + base, samples), received, checksum(sent),
                None if bad else CENTRE)
