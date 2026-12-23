# SPDX-License-Identifier: Apache-2.0
"""Watch LibreLane stdout, including the repair probe, without editing the flow."""
import json
from pathlib import Path
import re
import subprocess
import sys


def plateau(counts):
    # Fifteen completed rounds without lowering the best positive count.
    return (len(counts) > 15 and min(counts) > 0
            and min(counts[-15:]) >= min(counts[:-15]))


def monitor(command):
    counts = []
    with open("detail.log", "x") as log, open("rounds.jsonl", "x") as rounds:
        with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True, errors="replace") as proc:
            for line in proc.stdout:
                log.write(line)
                if re.search(r"DRT-0195\]\s+Start 0\w+ ", line) or "+ detailed_route " in line:
                    counts = []
                match = re.search(r"DRT-0199\]\s+Number of violations = (\d+)", line)
                if match:
                    counts.append(int(match[1]))
                    log.flush()
                    print(json.dumps(counts), file=rounds, flush=True)
                    if plateau(counts):
                        Path("stop.txt").write_text(
                            f"No improvement on {min(counts)} in 15 rounds: {counts[-15:]}\n")
                        proc.terminate()  # bubblewrap --die-with-parent
                        proc.wait()
                        return 15
            return proc.wait()


if __name__ == "__main__":
    sys.exit(monitor(sys.argv[1:]))
