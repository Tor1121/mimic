"""Exercise both stores with a fresh clean pass before each batch of edits."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

import inventory


def check(src, mutate, bench, latch):
    args = ["iverilog", "-g2012", "-I", src, "-s", bench + "_check",
            "-o", "test", "-DSTORAGE=" + str(latch)]
    if latch:
        cells = Path(os.environ["PDK_CELLS"])
        args.extend(["-DMIMIC_IHP_CELLS", "-DFUNCTIONAL", cells / "sg13cmos5l_udp.v",
                     cells / "sg13cmos5l_stdcell.v"])
    test = inventory.HERE / (bench + ".sv")
    subprocess.run([*args, test, *(src / f for f in mutate.CORE)], cwd=src.parent, check=True)
    result = subprocess.run(["vvp", "test"], cwd=src.parent, capture_output=True, text=True)
    if result.returncode == 0 and "PASS " in result.stdout:
        return None
    witness = re.search(r"FATAL: (.*?):(\d+): ([^\n]+)", result.stdout)
    if result.returncode != 1 or not witness or Path(witness[1]) != test:
        raise RuntimeError(result.stdout + result.stderr)
    return f"{test.name}:{witness[2]} {witness[3]}"


def run(output, bench, ids):
    output.mkdir(exist_ok=True, parents=True)
    with inventory.candidate() as (_, mutate):
        edits = [mutate.NONE, *inventory.changed(mutate)]
        for index in [0, *ids]:
            m = edits[index]
            with tempfile.TemporaryDirectory() as tmp:
                src = mutate.planted(m, tmp)
                sha = hashlib.sha256((src / m[0]).read_bytes()).hexdigest()
                results = {key: check(src, mutate, bench, i)
                           for i, key in enumerate(("flop", "latch"))}
                print(index, m[4], results, flush=True)
                if not index and any(results.values()):
                    raise ValueError("Unmodified design failed")
                row = dict(index=index, edit=m[4], mutant_sha256=sha, bench=bench, results=results)
                (output / f"{bench}-{index:03d}.json").write_text(json.dumps(row, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("bench")
    parser.add_argument("ids", type=int, nargs="+")
    args = parser.parse_args()
    run(args.output.resolve(), args.bench, args.ids)
