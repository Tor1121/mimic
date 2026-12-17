"""The expected printouts in the bench sheet, from the same scripts on
the model behind SPI. No simulated printout goes in the board records.
"""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

import bench_peers
from mimic import regs as R
from mimic.drivers import onewire_search
from mimic.host import Host
from mimic.sim import Sim

SW = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SW / "board"))

import experiment_demo  # noqa: E402
import keyboard_demo    # noqa: E402
import parts_demo       # noqa: E402


@pytest.fixture
def flash(tmp_path, monkeypatch):
    """Use the Pico directory layout so even the digest lines are checked."""
    for script in (experiment_demo, parts_demo, keyboard_demo):
        for name in script.FILES:
            src = SW / ("" if "/" in name else "board") / name
            dest = tmp_path / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(src.read_bytes())
    monkeypatch.chdir(tmp_path)
    return tmp_path


def check(script, lines, sim):
    hashes = []
    for name in script.FILES:
        digest = hashlib.sha256(Path(name).read_bytes()).hexdigest()[:16]
        hashes.append("sha256 %s %s" % (digest, name))
    assert lines[:len(hashes)] == hashes
    bench_peers.check_printout(script, lines[len(hashes):])
    for reg in (R.CTRL, R.DBG_PADOE, R.STREAM_TX, R.STREAM_RX, R.SYSCFG, R.PIN_MATCH):
        assert sim.bus.read(reg) == 0, reg


def test_internal_printout(flash):
    sim = Sim(spi=True)
    sim.model_bus.trace = None
    xfer, transfers, lines = sim.bus.xfer, [], []

    def record(tx):
        rx = xfer(tx)
        transfers.append([tx.hex(), rx.hex()])
        return rx

    sim.bus.xfer = record
    assert experiment_demo.run(Host(sim.bus), lines.append), lines
    if shutil.which("micropython"):
        path = flash / "traffic.json"
        path.write_text(json.dumps(transfers))
        run = subprocess.run(["micropython", str(SW / "tests/upy_replay.py"), str(path),
                              str(SW), "experiment_demo"], text=True, capture_output=True, timeout=60)
        assert run.returncode == 0, run.stdout + run.stderr
        assert run.stdout.splitlines()[:-1] == lines
    check(experiment_demo, lines, sim)


def test_one_tick_early_is_a_failure_even_with_the_flag():
    sim = Sim()
    write = sim.bus.write

    def early(addr, data):
        write(addr, data - 1 if addr == R.sm_reg(1, R.SM_WDT_LIMIT) else data)

    sim.bus.write = early
    lines = []
    assert not experiment_demo.run(Host(sim.bus), lines.append)
    assert "watchdog: 36 stalled ticks, flag 1: WRONG" in lines


def test_parts_printout(flash):
    assert parts_demo.SEARCH == onewire_search.programs()
    external = 0

    def pads():
        m = sim.model
        assert not m.pads_out & m.pads_oe & 0x31
        return 0x31 & ~(external | m.pads_oe)

    def hold(low, ticks):
        nonlocal external
        external = low
        sim.run(ticks)
        return pads()

    sim = Sim(spi=True, pads=pads)
    sim.model_bus.trace = None
    lines = []
    assert parts_demo.run(Host(sim.bus), lines.append, wire=lambda: bench_peers.OneWire(hold, 48),
                          i2c=lambda: bench_peers.I2C(hold)), lines
    check(parts_demo, lines, sim)


def test_a_missing_sensor_fails():
    class Missing:
        def scan(self):
            return [parts_demo.ROM]

    sim, lines = Sim(), []
    assert not parts_demo.run(sim.host, lines.append, parts=("search",), wire=Missing)
    assert lines[-1].endswith("WRONG")
    assert sim.model.sm_enable == 0


def test_keyboard_printout(flash):
    mask, plugged, lines = 0, False, []

    def switches(value):
        nonlocal mask
        mask = value

    def pads():
        if not plugged or pc.done:
            return 1 << 3
        m = sim.model
        assert m.pads_oe in (0, 12)
        sample = (m.pads_out >> 2 & 1, m.pads_out >> 3 & 1) if m.pads_oe else None
        driven = pc.clock(sample)
        if sample:
            assert driven == (0, 1)
        minus, plus = sample or driven
        return (mask << 11) | (plus << 3) | (minus << 2)

    def log(line):
        nonlocal plugged
        lines.append(line)
        if line == "waiting for the computer":
            plugged = True

    sim = Sim(spi=True, pads=pads)
    sim.model_bus.trace = None
    pc = bench_peers.computer(switches)
    keyboard_demo.run(Host(sim.bus), log, running=lambda: not pc.done and sim.model.cycle < 600000)
    assert pc.done and not pc.babble
    assert 2 <= min(pc.turnaround) <= max(pc.turnaround) <= 7.5
    check(keyboard_demo, lines, sim)
