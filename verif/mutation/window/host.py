# SPDX-License-Identifier: Apache-2.0
"""Run the host bench clean and verify each expected failure separately."""
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import mutate


def machine_site(expression, literal):
    # These expressions can move when adding a port or changing pin logic.
    text = (mutate.SRC / "mimic_sm.v").read_text()
    if text.count(expression) != 1:
        raise ValueError("Expected one occurrence of " + expression)
    start = text.index(literal, text.index(expression))
    line = text.count("\n", 0, start) + 1
    column = start - text.rfind("\n", 0, start)
    return f"mimic_sm.v:{line}:{column}"


CASES = {
    machine_site("cod_tx_run == 3'd7", "3'd7"): "stuffing",
    machine_site("ps_m5 = {set_count", "3'd4"): "SET high bit",
    machine_site("ps_m5 = {set_count", "3'd3"): "SET page",
    machine_site("px_m5 = {ss_data_bits", "3'd1"): "side page expected 0000e021 got 0000e022",
    machine_site("px_m5 = {ss_data_bits", "3'd0"): "side page expected 0000e021 got 00000000",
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
