#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Build main and three detached experimental chips, then audit the archived Pico table."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

from evidence import HERE, ROOT
import matrix

MAIN = "6034bc5cc17e9226092f7fc50cb24db48e83c659"


def run(*args, **kwargs):
    print("+", *args, flush=True)
    subprocess.run(args, check=True, **kwargs)


def build(dest, chip):
    if chip == "main":
        dest.mkdir()
        cmd = ("git", "archive", MAIN, "src", "sw/mimic", "verif/replay")
        tree = subprocess.check_output(cmd, cwd=ROOT)
        run("tar", "-xf", "-", "-C", dest, input=tree)
    else:
        run(sys.executable, "-B", HERE.parents[1] / "stage.py", "--variant", chip.lower(), dest)
    run("make", "-C", dest / "verif/replay")


def replay(work, chip, dest):
    sim = dest / "verif/replay/obj_dir/Vreplay_top"
    env = dict(os.environ,
               PYTHONPATH=os.pathsep.join(map(str, (dest / "sw", dest / "verif/replay"))),
               PYTEST_ADDOPTS="-p no:cacheprovider", PYTHONDONTWRITEBYTECODE="1",
               REPLAY_SIM=str(sim), REPLAY_LOG=str(work / (chip + ".tsv")),
               PICO_CHIP=chip, NEW_TRACE=str(work / chip))
    run(sys.executable, "-B", "-m", "pytest", "--noconftest", "--rootdir", HERE,
        "-q", "-s", "-p", "recorder", HERE / "replay_pico.py", HERE / "replay_older.py",
        env=env, cwd=dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path, help="new directory, including scratch output and worktrees")
    args = parser.parse_args()
    work = args.work.resolve()
    work.mkdir()
    for chip in matrix.CHIPS:
        dest = work / ("source-" + chip)
        build(dest, chip)
        replay(work, chip, dest)
    run(sys.executable, "-B", HERE / "matrix.py", work)
    run(sys.executable, "-B", HERE / "control.py", work / "source-C2",
        work / "source-E1", work / "regression")


if __name__ == "__main__":
    main()
