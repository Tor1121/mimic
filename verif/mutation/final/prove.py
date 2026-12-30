# SPDX-License-Identifier: Apache-2.0
"""Faults that change only what a register holds after reset, and that nothing can see.

With any value in the register after reset, the whole chip gives the same
outputs and is in the same state one clock later, for every input. This is the
question of e2double/after_reset.py, and so is the control that must fail.

    python3 verif/mutation/final/prove.py

Needs Yosys 0.65 (oss-cad-suite 2026-06-01), named by MUTATE_YOSYS."""
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "e2double"))
from after_reset import CONTROL, SM, open_up, unseen  # noqa: E402

REGISTERS = {
    "div_late, all machines": (SM + "div_late", 4),     # mimic_sm.v:816:82
    "rd_hold": (r"rd_hold|u_spi\.rd_hold", 1),          # mimic_spi.v:152:24
}

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        chip = open_up(Path(tmp))
        for name, (pattern, bits) in REGISTERS.items():
            if not unseen(Path(tmp), *chip, pattern, bits):
                sys.exit("Something can see the reset value of " + name)
            print("PASS nothing sees what it holds after reset:", name, flush=True)
        if unseen(Path(tmp), *chip, CONTROL):
            sys.exit("The question about the enable bits did not fail")
        print("PASS the reset value of the enable bits matters, and the solver says so")
