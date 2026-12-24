# SPDX-License-Identifier: Apache-2.0
"""Validate the complete MicroPython log or rehearse the same writes locally."""
import argparse
import json
from pathlib import Path
import re
import subprocess

import on_pico as P

HERE = Path(__file__).resolve().parent


def predictions():
    # A prediction about unmeasured behaviour is not a record from a Pico.
    want = {
        "readback": 0xfff000, "plain": 0x609, "suppress": 0x609,
        "outside-mask": 0x60a, "bit31": 0x609, "above-shift": 0x609,
        "stopped": 2, "idle-latch": 2, "release": 1, "restart-latch": 2,
        "restart": 3, "set": 1, "hold-set": 1, "mov": 2, "hold-mov": 2,
        "hold-dirs": 0x201, "release-dirs": 0x301, "hold-setdirs": 0x201,
        "switch-plane": 0x103, "replace-mask": 11, "remap": 0xa6, "set-remap": 0xd0,
        "toggle": 3, "enable-after-write": 3, "reselect": 2, "zero-width": 8,
        "left-data": 2, "left-suppressed": 2, "side-suppressed": 3,
        "side-priority": 2, "op3": 0x57ffffff, "irq-index": 9, "background": 0x30,
    }
    for bit in range(32):
        hit = (1 << bit) & 3
        want[f"sel{bit:02d}"] = (hit << 20) | 0x30
    want.update({
        "disabled": 0x20, "reenabled": 0x20, "restart-active": 0x30,
        "live-set": 0x30001, "live-mov": 0x30002, "live-setdirs": 0x30200,
        "live-outdirs": 0x30200, "live-skipdirs": 0x30300, "live-change": 0x30103,
        "out-stall": 0x10002, "out-release": 0x10003,
        "stall-side": 3, "after-side": 2, "after-side-pc": 3,
        "forced00": 1, "done00": 0x704, "forced31": 1, "done31": 0x704,
        "irq-race0": 8, "irq-race1": 8,
        "left-count": 0x30, "left-isr": 0x9a, "left-x": 0x123456, "left-y": 0x7800,
        "right-count": 0x30, "right-isr": 0xf0, "right-x": 0x345678, "right-y": 0x12,
        "early-count": 0x30, "early-isr": 0x9a, "early-x": 0x123, "early-y": 0x45,
        "double-join": 0x01010101, "out33": 255, "set7": 224, "side7": 224,
        "indexed": 1, "indexed-data": 0, "movdirs": 0x300,
        "wait-jmp0": 0, "wait-jmp1": 1,
    })
    return want


def compare(pairs, want):
    pairs = list(pairs)
    if [key for key, _ in pairs] != list(want):
        raise ValueError("missing, extra, duplicate or misplaced observation")
    return {key: (want[key], value) for key, value in pairs if value != want[key]}


def check_log(data, want=None, tag="D3"):
    rows = data.splitlines()
    if want is None:
        want = predictions()
    if (len(rows) != len(want) + 2 or rows[0] != f"{tag} RP2040 1"
            or rows[-1] != f"{tag} END {len(want):03d}"):
        raise ValueError("wrong board, version, length or incomplete capture")
    values = []
    for i, line in enumerate(rows[1:-1], 1):
        match = re.fullmatch(rf"{tag} {i:03d} ([a-z0-9-]+) ([0-9a-f]{{8}})", line)
        if match is None:
            raise ValueError(f"bad row {i}: {line!r}")
        name, raw = match.groups()
        values.append((name, int(raw, 16)))
    return compare(values, want)


class Model:
    """Map the four PIO register windows and shared instruction memory."""
    def __init__(self, compatibility=True, ignore_delay=True):
        from mimic import regs as R
        from mimic.sim import Sim
        self.sim = Sim()
        self.addr = {
            P.CTRL: R.CTRL, P.FSTAT: R.FSTAT, P.FDEBUG: R.FDEBUG, P.FLEVEL: R.FLEVEL,
            P.IRQ: R.IRQ, P.FORCE: R.IRQ_FORCE, P.OUT: R.DBG_PADOUT, P.OE: R.DBG_PADOE,
        }
        for sm in range(4):
            self.addr[P.TX0 + sm * 4] = R.sm_reg(sm, R.SM_TXF)
            self.addr[P.RX0 + sm * 4] = R.sm_reg(sm, R.SM_RXF)
            for reg in range(6):
                self.addr[P.CLK0 + sm * 24 + 4 * reg] = R.sm_reg(sm, reg)
        if compatibility:
            self.sim.host.pio_compat(outputs=True, mov=True, ignore_delay=ignore_delay)

    def read(self, addr):
        return self.sim.bus.read(self.addr[addr])

    def write(self, addr, value):
        if P.MEM <= addr < P.CLK0:
            assert not addr % 4 and 0 <= value <= 0xffff
            self.sim.host.load_program([value], offset=(addr - P.MEM) // 4)
        else:
            self.sim.bus.write(self.addr[addr], value)
        self.sim.run(3)

    def pause(self):
        self.sim.run(64)


def rehearse(compatibility=True, ignore_delay=True):
    bus = Model(compatibility, ignore_delay)
    values = []
    for group in (P.stopped, P.running, P.corners):
        group(bus, lambda name, value: values.append((name, value)))
    return compare(values, predictions()), bus.sim.model.cycle


def run_stopped(capture):
    """No SM time model or timing patch. Compare only stopped SM probes."""
    class Tape:
        def __init__(self, readings):
            self.ops = []
            self.readings = readings

        def write(self, offset, value):
            self.ops.append([offset, value])

        def read(self, offset):
            self.ops.append([offset])
            return 0 if self.readings is None else next(self.readings)

    blank = Tape(None)
    capture(blank)
    output = subprocess.check_output(["node", HERE / "emulator.js"], input=json.dumps(blank.ops), text=True)
    readings = iter(json.loads(output))
    replay = Tape(readings)
    values = capture(replay)
    if next(readings, None) is not None or replay.ops != blank.ops:
        raise ValueError("probe sequence changed during replay")
    return values


def emulator():
    def capture(bus):
        values = []
        for group in (P.stopped, P.corners):
            group(bus, lambda name, value: values.append((name, value)))
        return values

    values = run_stopped(capture)
    want = predictions()
    return compare(values, {k: want[k] for k, _ in values}), len(values)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", choices=("read", "model", "control", "emulator"))
    parser.add_argument("capture", type=Path, nargs="?")
    args = parser.parse_args()
    if (args.run == "read") != bool(args.capture):
        parser.error("only read takes a capture, which is required")
    if args.run == "read":
        differences = check_log(args.capture.read_text())
        print(f"{len(predictions())} Pico observations")
    elif args.run == "emulator":
        differences, rows = emulator()
        print(f"{rows} stopped-machine observations on the unmodified emulator")
    else:
        differences, clocks = rehearse(args.run == "model")
        print(f"{len(predictions())} predicted observations, {clocks} model clocks, no Pico")
    for key, (want, got) in differences.items():
        print(f"{key:20s} predicted {want:08x} observed {got:08x}")
    print(f"{len(differences)} differences")
    if args.run in ("model", "read") and differences:
        raise SystemExit(1)
