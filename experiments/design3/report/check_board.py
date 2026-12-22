# SPDX-License-Identifier: Apache-2.0
"""Install from a trusted local file. Compare bus transactions, then use pins."""
import os
from pathlib import Path
import shutil
import subprocess

import pytest

from mimic import regs as R
from mimic.sim import Sim
from mimic.spi import SpiBus

from bench import Probe
from board_image import Recorder, configure, image
from load_report import IDLE, MODES, STOPPED, preflight, install_after_reset, load_after_reset
from retry_bench import RetryingEndpoint, WINDOW

HERE = Path(__file__).resolve().parent
UPY = os.environ.get("MICROPYTHON") or shutil.which("micropython")


def _setup(sim, mode):
    sim.host.bus = trace = Recorder(sim.host.bus)
    preflight(trace)
    configure(sim.host, mode)
    return trace.records


def _deliver(mode, sim):
    report = bytes.fromhex("6a7ffc7e5290b3ff")
    framed = mode in ("sof", "recover")
    line = Probe(report, repeat=mode != "single", frame_number=0 if framed else None)
    sim._pads = lambda: line.sample(sim.model.pads_oe, sim.model.pads_out) & (12 if framed else 13)
    sim.run(53_000 if framed else 4608)
    assert line.check(report)
    if mode == "recover":
        assert 62 <= line.usb_end - line.ether_start <= 65


@pytest.mark.parametrize("mode", MODES)
def test_loader(mode, tmp_path):
    expected = Sim(pads=lambda: 8)
    reference = _setup(expected, mode)
    target = Sim(pads=lambda: 8)
    trace = Recorder(target.bus)
    path = tmp_path / "report.bin"
    path.write_bytes(image(mode))
    assert load_after_reset(trace, path) == mode
    assert trace.records == reference
    assert (target.pc, target.out, target.oe) == (expected.pc, expected.out, expected.oe)
    _deliver(mode, target)
    assert trace.records == reference


@pytest.mark.parametrize("mode", ["sof", "recover"])
def test_loader_spi(mode):
    # Long setup with the real SpiBus and modeled serial transfer latency.
    sim = Sim(pads=lambda: 8, spi=True)
    assert install_after_reset(sim.bus, image(mode)) == mode
    if mode == "recover":
        peer = RetryingEndpoint(first_frame=0)
        sim._pads = lambda: peer.sample(sim.model.pads_oe, sim.model.pads_out)
        sim.run(144_000 + WINDOW)
        assert len(peer.rows) == 3 and peer.line is None
    else:
        _deliver(mode, sim)


@pytest.mark.skipif(not UPY, reason="set MICROPYTHON to a Unix MicroPython executable")
@pytest.mark.parametrize("mode", MODES)
def test_micropython(mode, tmp_path):
    # Record the reference calls through SpiBus. Reads need the reply byte
    # count even though the peripheral is a recorded fixture on MicroPython.
    sim = Sim(pads=lambda: 8)
    expected = bytearray()

    def exchange(tx):
        assert len(tx) < IDLE
        # This part checks serialization only. Apply each transaction
        # directly at the register bus and ignore the SPI status byte.
        if tx[0] & 128:
            sim.bus.write(tx[0] & 127, int.from_bytes(tx[1:], "little"))
            rx = bytes(len(tx))
        else:
            word = sim.bus.read(tx[0])
            rx = bytes(1) + word.to_bytes(len(tx) - 1, "little")
        expected.extend(bytes([len(tx)]) + tx + rx)
        return rx

    def idle(clocks):
        sim.model_bus.idle(clocks)
        expected.extend(bytes([IDLE]) + clocks.to_bytes(4, "little"))

    sim.host.bus = SpiBus(exchange, idle)
    _setup(sim, mode)
    path = tmp_path / "report.bin"
    path.write_bytes(image(mode))
    trace = tmp_path / "spi.bin"
    trace.write_bytes(expected)
    sw = Path(R.__file__).resolve().parents[1]
    env = dict(os.environ, MICROPYPATH=f"{HERE}:{sw}:.frozen")
    result = subprocess.run([UPY, str(HERE / "board_probe.py"), str(path), str(trace)],
                            env=env, text=True, capture_output=True)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "matched " + mode


class Stub:
    """A stopped chip unless a specific register reports otherwise."""
    def __init__(self, overrides=None):
        self.state = {R.ID: R.ID_VALUE, R.PINS: 8}
        self.state.update(overrides or {})
        self.writes, self.reads = [], []

    def read(self, reg):
        self.reads.append(reg)
        return self.state.get(reg, 0)

    def write(self, reg, value):
        self.writes.append((reg, value))

    def idle(self, ticks):
        raise AssertionError("should stop before the first wait")


def test_damaged_file():
    good = bytearray(image())
    for data in (b"", good[:-1], good + bytes(1),
                 *[good[:i] + bytes([good[i] ^ 127]) + good[i+1:]
                   for i in (0, 5, 6, 70, len(good) - 1)]):
        bus = Stub()
        with pytest.raises(ValueError):
            install_after_reset(bus, data)
        assert not bus.reads and not bus.writes


def test_preflight():
    blob = image()
    for reg in (R.ID,) + STOPPED:
        bus = Stub({reg: 1})
        with pytest.raises(ValueError):
            install_after_reset(bus, blob)
        assert not bus.writes
    for pins in (0, 4, 12, 9):
        bus = Stub({R.PINS: pins})
        with pytest.raises(ValueError):
            install_after_reset(bus, blob)
        assert not bus.writes


def test_missing_comparator():
    bus = Stub({R.PIN_MATCH: 0x000C000C})
    with pytest.raises(ValueError, match="readback failed"):
        install_after_reset(bus, image())
    assert bus.writes == [(R.PIN_MATCH, 0x000C000C), (R.PIN_MATCH_B, 0x000C0000), (R.CTRL, 0)]
    assert bus.reads[-1] == R.PIN_MATCH_B
