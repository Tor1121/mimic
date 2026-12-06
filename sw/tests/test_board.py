"""The code that will run on the board next to the chip (sw/board/)."""
import json
import pathlib
import shutil
import subprocess
import sys

import pytest

from mimic.asm import assemble
from mimic.sim import Sim

SW = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SW / "board"))

import programs      # noqa: E402
import selftest      # noqa: E402


def test_programs_module_is_current():
    """sw/board/programs.py is what the assembler makes of sw/examples today."""
    built = {}
    for line in (SW / "board" / "Makefile").read_text().splitlines():
        if line.startswith("EXAMPLES ="):
            for example in line.split("=")[1].split():      # one file may hold several programs
                built.update(assemble((SW / "examples" / f"{example}.pio").read_text()))
    names = [n for n in dir(programs) if not n.startswith("_") and n != "Program"]
    assert sorted(names) == sorted(built), "run make -C sw/board programs.py"
    for name in names:
        assert getattr(programs, name) == built[name], f"{name}: run make -C sw/board programs.py"


def recorded_selftest():
    sim = Sim(spi=True)
    log = []
    inner = sim.bus.xfer

    def xfer(tx):
        rx = inner(tx)
        log.append([bytes(tx).hex(), bytes(rx).hex()])
        return rx
    sim.bus.xfer = xfer
    lines = []
    ok = selftest.run(sim.host, lines.append)
    return ok, lines, log, sim


def test_selftest_passes_on_the_model():
    ok, lines, log, sim = recorded_selftest()
    assert ok, lines
    assert "all correct" in lines[-1]
    assert sim.model.sm_enable == 0                      # leaves the chip quiet


def test_selftest_notices_a_broken_chip():
    """The self-test is only worth running if it can fail."""
    for breakage in ("id", "loopback"):
        sim = Sim(spi=True)
        inner = sim.bus.xfer
        if breakage == "id":
            sim.bus.xfer = lambda tx: bytes(len(tx))                 # MISO stuck low
        else:
            def xfer(tx, inner=inner):                               # SYSCFG writes lost
                return inner(tx) if tx[0] != 0x80 | selftest.R.SYSCFG else bytes(len(tx))
            sim.bus.xfer = xfer
        lines = []
        try:
            result = selftest.run(sim.host, lines.append, timeout=300)
        except TimeoutError:
            result = False
            lines.append("no byte arrived")
        assert result is False, (breakage, lines)


@pytest.mark.skipif(shutil.which("micropython") is None, reason="micropython not installed")
def test_selftest_under_micropython(tmp_path):
    """The host library, the SPI bus and the self-test run under MicroPython
    and put byte for byte the same traffic on the wire as under CPython."""
    ok, lines, log, sim = recorded_selftest()
    path = tmp_path / "traffic.json"
    path.write_text(json.dumps(log))
    r = subprocess.run(["micropython", str(SW / "tests" / "upy_replay.py"), str(path), str(SW)],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    assert f"{len(log)} transactions identical" in r.stdout


def test_the_usb_demo_sets_the_device_up_and_switches_the_pull_up_on():
    """sw/board/usb_demo.py up to its loop: the four machines run, and the
    pad named as `attach` drives 1 (it feeds the pull-up resistor that tells
    a computer a device is there) until it is switched off again."""
    import usb_demo
    sim = Sim()
    usb_demo._sleep_ms = lambda ms: None
    said = []
    usb_demo.run(sim.host, seconds=0, attach=6, log=said.append)
    sim.run(4)
    assert sim.model.pads_oe >> 6 & 1 and sim.model.pads_out >> 6 & 1
    assert sim.model.sm_enable == 0b1111 and said == ["waiting for the computer"]
    usb_demo.pull_up(sim.host, 6, False)
    sim.run(4)
    assert not sim.model.pads_oe >> 6 & 1
