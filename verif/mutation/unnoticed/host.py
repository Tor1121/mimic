# SPDX-License-Identifier: Apache-2.0
"""Require a clean pass and the specific pin mismatch for each mutant."""
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import mutate


def run(work, fault=None, mismatch=None):
    src = mutate.planted(fault, work) if fault else mutate.SRC
    binary = work / "host"
    print(fault[4] if fault else "clean", flush=True)
    subprocess.run(["iverilog", "-g2012", "-I", src, "-s", "host", "-o", binary,
                    HERE / "host.sv", *(src / f for f in mutate.CORE + mutate.SHELL)], check=True)
    result = subprocess.run(["vvp", binary], text=True, stdout=subprocess.PIPE)
    print(result.stdout.strip())
    if fault:
        if not result.returncode or ": " + mismatch not in result.stdout:
            raise SystemExit("missing expected failure: " + mismatch)
    elif result.returncode or "PASS startup SCK" not in result.stdout:
        raise SystemExit("clean design failed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        run(Path(tmp))
        for place, mismatch in [
            ("mimic_sm.v:648:55", "page retention expected 0000e029 got 0000e021"),
            ("mimic_spi.v:142:22", "startup SCK expected e0 got 00"),
        ]:
            fault, = [m for m in mutate.all_candidates([place.split(":")[0]])
                      if m[4].split()[0] == place]
            run(Path(tmp) / place, fault, mismatch)
