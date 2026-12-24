# SPDX-License-Identifier: Apache-2.0
"""Watch flow output, including the repair probe, without editing the flow."""
import json
from pathlib import Path
import re
import subprocess
import sys
import time


def plateau(counts):
    # Fifteen completed rounds without lowering the best positive count.
    return (len(counts) > 15 and min(counts) > 0
            and min(counts[-15:]) >= min(counts[:-15]))


def checkpoint():
    # RepairRouting removes its temporary probe on return, even on errors.
    # Link the probe files outside its scratch directory on the same volume.
    root = Path("runs/wokwi")
    for probe in root.glob("*-project-repairrouting/tmp*/runs/wokwi/01-*-detailedrouting"):
        for src in probe.rglob("*"):
            if src.is_file() and not src.is_symlink():
                dest = Path("probe-checkpoint") / src.relative_to(root)
                dest.parent.mkdir(parents=True, exist_ok=True)
                if not dest.exists():
                    try:
                        dest.hardlink_to(src)
                    except FileNotFoundError:
                        continue


def monitor(command):
    counts = []
    next_save = 0
    with open("detail.log", "x") as log, open("rounds.jsonl", "x") as rounds:
        with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True, errors="replace") as proc:
            for line in proc.stdout:
                log.write(line)
                if time.monotonic() >= next_save or "DRT-0199]" in line:
                    log.flush()
                    checkpoint()
                    next_save = time.monotonic() + 5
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
