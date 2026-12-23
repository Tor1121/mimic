# SPDX-License-Identifier: Apache-2.0
"""MIMIC_CHIP names a staged E1 tree (experiments/design3/stage.py)."""
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
CHIP = Path(os.environ["MIMIC_CHIP"]).resolve()
sys.path[:0] = [str(HERE), str(CHIP / "sw"), str(CHIP / "sw/tests"), str(CHIP / "verif/replay"), str(HERE.parent / "pico"),
                str(ROOT / "experiments/design3/overlap"), str(ROOT)]
