# SPDX-License-Identifier: Apache-2.0
"""Check a lookup experiment separately from the stock qualification evidence."""
from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

from prepare import require, redirect
from launch import digest, inventory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "timed"))
import run as timed


def matched(left, right, size):
    require(size > 0, "Expected a positive prefix length")
    h = sha256()
    with left.open("rb") as a, right.open("rb") as b:
        while size:
            n = min(1024*1024, size)
            x, y = a.read(n), b.read(n)
            require(len(x) == n and x == y, "Different logs or short prefix")
            h.update(x)
            size -= n
    return h.hexdigest()


def counts(raw, expected):
    """Recompute the sampled-control total from the actual annotation count."""
    rows = raw.splitlines()
    require(len(rows) == 1, "Expected one annotation")
    values = tuple(map(int, rows[0].split()))
    modules, cells, ends = expected
    audits = tuple((k + 4095) // 4096 if modules > 1024 else k for k in (cells, ends))
    require(values == (*expected, *audits, 0, 0), "Different index, audit stride or fallback")
    return dict(modules=modules, cells=cells, wire_ends=ends, checked_cells=audits[0],
                checked_ends=audits[1], fallbacks=0)


def shared(stock, trial, library):
    names = ("trial.sdf", "image", "audit.vpi")
    inputs = {k: digest(stock/k) for k in names}
    for name in ("trial.sdf", "audit.vpi"):
        require(digest(trial/name) == inputs[name], "Changed copied input " + name)
    require(redirect((stock/"image").read_bytes(), library) == (trial/"image").read_bytes(),
            "Changed executable beyond lookup library")
    annotation = counts((trial/"lookup.tsv").read_text(), inventory(stock))
    return dict(inputs=inputs, indexed_library=digest(library), indexed_image=digest(trial/"image"),
                annotation=annotation)


def partial(stock, trial, library, size):
    """Return deliberately incomplete evidence, even if the run has since finished."""
    portion = matched(stock/"run.log", trial/"run.log", size)
    return dict(scope="loader prefix only", prefix_bytes=size, matched_sha256=portion,
                **shared(stock, trial, library))


def audit(chip, variant, corner, stock, trial, library, prefix):
    data = json.loads((trial/"lookup.json").read_bytes())
    checked = shared(stock, trial, library)
    annotation = checked.pop("annotation")
    require(all(data[k] == v for k, v in {**checked, **annotation}.items()), "Changed inputs or counts")
    require(set(data["output"]) == {"paths.txt", "run.log", "lookup.tsv", "vvp.exit"},
            "Missing output")
    for name, expected in data["output"].items():
        require(digest(trial/name) == expected, "Changed alternate output " + name)
    if prefix:
        mode = "prefix"
        raw = matched(stock/"run.log", trial/"run.log", prefix)
    else:
        mode = "entire"
        require((stock/"vvp.exit").read_bytes() == b"0\n", "Unfinished stock run")
        raw = digest(stock/"run.log")
        require(raw == data["output"]["run.log"] and
                digest(stock/"paths.txt") == data["output"]["paths.txt"], "Different stock outputs")
    with TemporaryDirectory() as scratch:
        work = Path(scratch)
        archived, warnings, info = timed.prepare(chip, variant, stock/"chip.v", stock/"corner.sdf",
                                                  corner, work)
        for name, expected in info["derived"].items():
            require(digest(stock/name) == expected, "Cannot reproduce stock " + name)
        for name in timed.RAW:
            shutil.copyfile(trial / name, work / name)
        info.update(timed.inspect(work, timed.COUNT[variant], corner, warnings, archived))
    return {"scope": "indexed simulator only", "comparison": mode, "prefix_bytes": prefix,
            "matched_sha256": raw, "annotation": annotation, "result": info}


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    p = ArgumentParser(description=__doc__)
    p.add_argument("chip", type=Path)
    p.add_argument("variant", choices=timed.COUNT)
    p.add_argument("corner", choices=("fast", "slow"))
    p.add_argument("stock", type=Path)
    p.add_argument("trial", type=Path)
    p.add_argument("library", type=Path)
    p.add_argument("--prefix", type=int, default=0, help="only this many stock log bytes, while stock VVP runs")
    p.add_argument("--loading", action="store_true", help="inputs and log prefix only, no timing verdict")
    a = p.parse_args()
    pair = a.stock.resolve(), a.trial.resolve(), a.library.resolve(), a.prefix
    # The untouched preparation program prints two diagnostic lines. It runs
    # in a child process, so redirect the descriptor it inherits too.
    with os.fdopen(os.dup(sys.stdout.fileno()), "w") as output:
        os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
        receipt = partial(*pair) if a.loading else audit(a.chip.resolve(), a.variant, a.corner, *pair)
        print(json.dumps(receipt, sort_keys=True, indent=2, allow_nan=False), file=output)
