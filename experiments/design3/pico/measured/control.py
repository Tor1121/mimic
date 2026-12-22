#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Use the original C2 model as the direct oracle for E1 with both new bits off."""
import argparse
import os
from pathlib import Path
import struct
import subprocess
import sys

from evidence import HERE, EXTRA, RAW, read, recent
import matrix as M


def negative(c2, e1):
    # A blind write of the new control bits must produce observable
    # differences solely on E1. Deliberately omit register readback.
    # Positive and negative witnesses are the pad or direction changes.
    from mimic import regs as R
    from mimic.store import MimicStore

    def trial(bit, mode):
        m = MimicStore()
        frames = []
        target = (2, 0) if bit == 64 else (0, 2)
        cmd = 0xa001 if bit == 64 else 0xa061   # MOV PINS,X or MOV PINDIRS,X
        # Two output bits, inline selected at bit 2, X=2. Gate low.
        for addr, val in ((R.PIO_COMPAT, 31 | mode),
                          (R.sm_reg(0, R.SM_PINCTRL), 2 << 20),
                          (R.sm_reg(0, R.SM_EXECCTRL), 0x1f000 | (1 << 18) | (2 << 19)),
                          (R.sm_reg(0, R.SM_INSTR), 0xe022),
                          (R.sm_reg(0, R.SM_INSTR), cmd)):
            for i in range(4):
                m.step(0, None if i else ("w", addr, val))
                outputs = (m.core.pads_out, m.core.pads_oe)
                assert outputs == (target if len(frames) >= 17 else (0, 0))
                frames.append(struct.pack("<HHBBIHBxxx", 0, 0, 0 if i else 2, addr, val, *outputs))
        packet = b"".join(frames)
        for binary in (c2, e1):
            proc = subprocess.run([binary], input=packet, stdout=subprocess.PIPE, check=False)
            result = proc.stdout.decode().strip()
            mismatch = binary == e1 and bool(bit & mode)
            expected = ("clock 17: the Verilog drives 0x0000 (enables 0x00), "
                        f"the model drove 0x{target[0]:04x} (0x{target[1]:02x})"
                        if mismatch else "20 clocks identical")
            assert (proc.returncode, result) == (int(mismatch), expected), (binary, bit, mode, result)
            print("E1" if binary == e1 else "C2", f"mode={31|mode:02x}", f"word={cmd:04x}", result)

    for bit in (64, 128):
        for mode in (0, 64, 128, 192):
            trial(bit, mode)


def run(c2, e1, work):
    work.mkdir()
    assert c2 != e1
    target = e1 / "verif/replay"
    binary = target / "obj_dir/Vreplay_top"
    source = c2 / "sw"
    sys.path.insert(0, str(source))
    env = dict(os.environ, PYTHONPATH=os.pathsep.join((str(source), str(target))),
               PYTHONDONTWRITEBYTECODE="1", PYTEST_ADDOPTS="-p no:cacheprovider",
               PICO_CHIP="C2", REPLAY_SIM=str(binary), NEW_TRACE=str(work / "output"),
               REPLAY_LOG=str(work / "control.tsv"))
    subprocess.run([sys.executable, "-B", "-m", "pytest", "--noconftest", "--rootdir", HERE,
                    "-q", "-s", "-p", "recorder", HERE / "replay_pico.py"],
                   check=True, env=env, cwd=c2)
    got = M.load_trace(work / "output", "C2")
    expected = M.rows_from_table((HERE / "rows.tsv").read_text())["C2"]
    keys = {(r.group, r.key) for r in recent(read(RAW), read(EXTRA))}
    assert len(keys) == 623 and got == {k: expected[k] for k in keys}
    logs = (work / "control.tsv").read_text().splitlines()
    earlier = [line.split("\t", 1)[1] for line in (HERE / "native.tsv").read_text().splitlines()
               if line.startswith("C2\treplay_pico.py::")]
    assert len(logs) == 8 and sorted(logs) == sorted(earlier)
    negative(c2 / "verif/replay/obj_dir/Vreplay_top", binary)
    print("C2 model vs E1 RTL, 623 rows, 8 tests, 12 short positive and 4 negative controls passed")


if __name__ == "__main__":
    cmd = argparse.ArgumentParser(description=__doc__)
    for k in ("c2", "e1", "work"):
        cmd.add_argument(k, type=Path)
    args = cmd.parse_args()
    run(args.c2.resolve(), args.e1.resolve(), args.work.resolve())
