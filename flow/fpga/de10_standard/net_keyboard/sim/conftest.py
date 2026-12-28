# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sys.path[:0] = [str(HERE), str(ROOT / "sw"), str(ROOT / "sw/tests"), str(HERE.parent / "pico"), str(HERE.parent / "pc")]
