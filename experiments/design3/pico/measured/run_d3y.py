# SPDX-License-Identifier: Apache-2.0
"""Repeat just D3Y against the five already compiled chip trees."""
from argparse import ArgumentParser
import os
from pathlib import Path
import subprocess
import sys

from matrix import CHIPS

HERE = Path(__file__).resolve().parent


def replay(work, name, tree):
    replay_dir = tree / "verif/replay"
    sim = replay_dir / "obj_dir/Vreplay_top"
    if not sim.is_file():
        raise FileNotFoundError(sim)
    env = dict(os.environ,
               PYTHONPATH=os.pathsep.join(map(str, (tree / "sw", replay_dir))),
               PYTEST_ADDOPTS="-p no:cacheprovider", PYTHONDONTWRITEBYTECODE="1",
               REPLAY_SIM=str(sim), REPLAY_LOG=str(work / (name + ".tsv")),
               PICO_CHIP=name, NEW_TRACE=str(work / name))
    print(f"Replaying {name} on {sim}", flush=True)
    subprocess.run([sys.executable, "-B", "-m", "pytest", "--noconftest", "--rootdir",
                    HERE, "-q", "-s", "-p", "recorder", HERE / "replay_d3y.py"],
                   cwd=tree, env=env, check=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path, help="new output directory")
    parser.add_argument("trees", nargs=5, type=Path, help="in order " + ", ".join(CHIPS))
    args = parser.parse_args()
    dest = args.work.resolve()
    dest.mkdir()
    for name, tree in zip(CHIPS, args.trees, strict=True):
        replay(dest, name, tree.resolve())
