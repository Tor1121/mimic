# SPDX-License-Identifier: Apache-2.0
"""Run the host bench clean and verify each expected failure separately."""
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import mutate

CASES = {
    "mimic_sm.v:457:65": "stuffing",
    "mimic_sm.v:614:37": "SET high bit",
    "mimic_sm.v:614:55": "SET page",
    "mimic_sm.v:617:40": "side page expected 0000e021 got 0000e022",
    "mimic_sm.v:617:62": "side page expected 0000e021 got 00000000",
    "mimic_spi.v:145:55": "short high",
    "mimic_spi.v:142:40": "early select",
}


def run(src, work, failure=None):
    binary = work / "host"
    subprocess.run(["iverilog", "-g2012", "-I", src, "-s", "host", "-o", binary,
                    HERE / "host.sv", *(src / f for f in mutate.CORE + mutate.SHELL)], check=True)
    result = subprocess.run(["vvp", binary], text=True, stdout=subprocess.PIPE)
    print(result.stdout.strip())
    if failure:
        if not result.returncode or ": " + failure not in result.stdout:
            raise SystemExit("missing expected failure: " + failure)
    elif result.returncode or "PASS host" not in result.stdout:
        raise SystemExit("clean design failed")


if __name__ == "__main__":
    candidates = mutate.all_candidates(mutate.CORE + mutate.SHELL)
    with tempfile.TemporaryDirectory() as tmp:
        run(mutate.SRC, Path(tmp))
        for place, failure in CASES.items():
            mutant, = [m for m in candidates if m[4].split()[0] == place]
            print(mutant[4])
            work = Path(tmp) / failure
            run(mutate.planted(mutant, work), work, failure)
