# SPDX-License-Identifier: Apache-2.0
"""Replay the two timing hypotheses on the chip. Never opens a board."""
import os
from pathlib import Path
import subprocess

import pytest

import timing_pair as pair


def transcript(values):
    rows = ["D3I RP2040 1 20002927 125000000", "D3I Synthetic RP2040", "D3I Test firmware"]
    rows.extend(f"{label} {value}" for label, value in zip(pair.LABELS, values, strict=True))
    return "\r\n".join(rows) + "\r\n"


def test_parse():
    for values in (pair.DIRECT, pair.QUEUED, (0, 1, 1, 1, 0, 1, 0), (0, 1, 0, 1, 0, 1, 1)):
        assert pair.parse(transcript(values)) == values
    raw = transcript(pair.DIRECT)
    for bad in (raw[:-3], raw + "extra\r\n", raw.replace("20002927", "20003927"),
                raw.replace("only SM0", "only SM1"), raw.replace("advanced 0", "advanced 2"),
                raw.replace("must be 0 0", "must be 0 1"), raw.replace("must be 1 1", "must be 1 0")):
        with pytest.raises(ValueError):
            pair.parse(bad)


def test_capture(tmp_path, monkeypatch):
    # No serial port. Pin real source bytes and mock only the connection.
    folder, stored = tmp_path / "capture", tmp_path / "inputs"
    source_dir = os.environ.get("PICO_TIMING_SOURCES")
    files = pair.sources(Path(source_dir) if source_dir else None)
    stored.mkdir()
    for name, data in files.items():
        (stored / name).write_bytes(data)

    def simulated(cmd, stdout, stderr, timeout):
        assert cmd == ["synthetic", "connect", "spare",
                       "+", "run", str(folder / "board.py"),
                       "+", "run", str(folder / "pio_restart_edge.py"),
                       "+", "soft-reset", "+", "run", str(folder / "pio_inject_delay.py")]
        stdout.write(transcript(pair.DIRECT).encode())
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(pair.shutil, "which", lambda name: "synthetic")
    monkeypatch.setattr(pair.subprocess, "run", simulated)
    pair.capture(folder, "spare", stored)
    assert pair.check(folder) == 0
    with pytest.raises(FileExistsError):
        pair.capture(folder, "spare", stored)
    raw = folder / "raw.txt"
    raw.write_bytes(transcript(pair.QUEUED).encode())
    with pytest.raises(ValueError, match="changed"):
        pair.check(folder)
    digest = folder / "SHA256SUMS"
    digest.write_text(pair.manifest(folder))
    assert pair.check(folder) == 1
    (folder / "exit.txt").write_text("incomplete\n")
    digest.write_text(pair.manifest(folder))
    with pytest.raises(ValueError, match="transfer"):
        pair.check(folder)
    (folder / "pio_restart_edge.py").write_bytes(b"not the pinned probe")
    digest.write_text(pair.manifest(folder))
    with pytest.raises(ValueError, match="differs"):
        pair.check(folder)


@pytest.mark.parametrize("option", (0, 4, 32))
def test_joint_observations(option):
    from mimic import regs as R
    from mimic.sim import Sim

    sim = Sim()
    w, r = sim.bus.write, sim.bus.read
    if option:
        w(R.PIO_COMPAT, option)
    assert r(R.PIO_COMPAT) == option

    def jump(sm, addr):
        w(R.sm_reg(sm, R.SM_INSTR), addr)
        sim.run(1)

    def pc(sm=0):
        return r(R.sm_reg(sm, R.SM_ADDR))

    def setup(words, machines, base, divider):
        sim.host.load_program(words, sm=range(machines), offset=base)
        wrap = ((base + 1) << R.EXECCTRL_WRAP_TOP_LSB) | (base << R.EXECCTRL_WRAP_BOTTOM_LSB)
        for sm in range(machines):
            w(R.sm_reg(sm, R.SM_CLKDIV), divider << 16)
            w(R.sm_reg(sm, R.SM_EXECCTRL), wrap)

    def restart(base, before, after):
        setup([0x8080, 0x8080], 2, base, 1)       # PULL NOBLOCK twice

        def trial(mask):
            w(R.CTRL, 0x30)
            jump(0, base)
            jump(1, base)
            assert pc() == pc(1) == base
            w(R.CTRL, 0x303)
            sim.run(before)
            w(R.CTRL, 3 | mask)
            sim.run(after)
            w(R.CTRL, 0)
            # The mask write and the stop write each see both enables high.
            expected = base + ((before + after + 2) % 2)
            left, right = pc(), pc(1)
            assert left == right == expected
            return int(left != right)

        zero = trial(0)
        jump(0, base + int(pc(1) == base))
        one = int(pc() != pc(1))
        return zero, one, trial(0x10), trial(0x20)

    def delay(base, width):
        setup([0xbf42, 0xa042], 1, base, 60000)     # NOP [31] then NOP

        def pulse():
            w(R.CTRL, 0x101)
            sim.run(width)
            w(R.CTRL, 0)

        def remaining():
            return (r(R.sm_reg(0, R.SM_DBG_STATE)) >> 16) & 31

        result = []
        for action in ("none", "restart", "inject"):
            w(R.CTRL, 0x10)
            jump(0, base)
            pulse()
            assert pc() == base + 1 and remaining() == 31
            if action == "restart":
                w(R.CTRL, 0x10)
            elif action == "inject":
                w(R.sm_reg(0, R.SM_INSTR), 0xa042)
                sim.run(1)
            kept = action == "none" or (action == "inject" and option == 32)
            assert pc() == base + 1 and remaining() == (31 if kept else 0)
            pulse()
            result.append(int(pc() == base))
            assert remaining() == (30 if kept else 0)
        return tuple(result)

    for base in (0, 30):
        for before, after, width in ((8, 8, 0), (7, 8, 19), (8, 7, 51), (7, 7, 3)):
            got = restart(base, before, after) + delay(base, width)
            assert got == (pair.DIRECT if option == 32 else pair.QUEUED)


@pytest.mark.parametrize("enabled", (False, True))
def test_restart_dequeue(enabled):
    # A separate digital control inspired by the ordinary PULL BLOCK trace.
    # Stopped PC parity alone cannot establish a FIFO pop on silicon.
    from mimic import regs as R
    from mimic.sim import Sim

    sim = Sim()
    w, r = sim.bus.write, sim.bus.read
    if enabled:
        w(R.PIO_COMPAT, 32)
    for sm in (0, 1):
        bit = 1 << sm
        sim.host.load_program([0x80a0, 1], sm=sm)
        w(R.sm_reg(sm, R.SM_CLKDIV), 60000 << 16)
        for restart in (0, bit << 4):
            w(R.CTRL, bit << 4)
            w(R.sm_reg(sm, R.SM_INSTR), 0)
            sim.run(1)
            w(R.sm_reg(sm, R.SM_TXF), 1)
            assert r(R.FLEVEL) == 1 << (8 * sm)
            w(R.CTRL, bit | (bit << 8))
            w(R.CTRL, bit | restart)             # PULL and restart on the same tick
            w(R.CTRL, 0)
            assert r(R.sm_reg(sm, R.SM_ADDR)) == 1
            assert r(R.FLEVEL) == 0
            assert r(R.sm_reg(sm, R.SM_DBG_OSR)) == 1
            assert (r(R.sm_reg(sm, R.SM_DBG_STATE)) >> 8) & 63 == (32 if restart else 0)
