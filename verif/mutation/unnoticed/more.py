# SPDX-License-Identifier: Apache-2.0
"""Require a clean pass and a particular SPI readback for each width edit."""
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import mutate


def run(fault=None, expected=None):
    with tempfile.TemporaryDirectory() as tmp:
        src = mutate.planted(fault, tmp) if fault else mutate.SRC
        binary = Path(tmp) / "host"
        print(fault[4] if fault else "clean", flush=True)
        subprocess.run(["iverilog", "-g2012", "-I", src, "-s", "host", "-o", binary,
                        HERE / "more.sv", *(src / f for f in mutate.CORE + mutate.SHELL)], check=True)
        result = subprocess.run(["vvp", binary], text=True, stdout=subprocess.PIPE)
        print(result.stdout.strip())
        if fault:
            if not result.returncode or ": " + expected not in result.stdout:
                raise SystemExit("missing expected failure: " + expected)
        elif result.returncode or "PASS widths" not in result.stdout:
            raise SystemExit("clean design failed")


if __name__ == "__main__":
    run()
    candidates = mutate.all_candidates(["mimic_sm.v"])
    for site, expected in [
        ("600:35", "Manchester expected 6000 got 00002000"),
        ("653:73", "SET three expected e022 got 0000e021"),
        ("653:91", "SET one expected e021 got 0000e022"),
        ("655:40", "SIDE five expected e022 got 0000e021"),
        ("655:61", "SIDE three expected e021 got 0000e022"),
        ("655:82", "SIDE three data expected e022 got 0000e021"),
    ]:
        fault, = [m for m in candidates if m[4].split()[0] == "mimic_sm.v:" + site]
        run(fault, expected)
