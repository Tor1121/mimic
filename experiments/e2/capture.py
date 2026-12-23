# SPDX-License-Identifier: Apache-2.0
"""Archive the recorded RTL inputs, outputs and shift events, then replay the checks."""
import argparse
from hashlib import sha256
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from bit_check import check

CASES = ("clean", "usb", "eth", "both")
FILES = ("job.bin", "shifts.txt")


def pack(work, out):
    out.mkdir()
    results = {}
    for case in CASES:
        original = work / ("probe-" + case)
        saved = out / case
        saved.mkdir()
        record = check(original, case)
        assert json.loads((original / "bit-check.json").read_text()) == record
        for name in FILES:
            raw = (original / name).read_bytes()
            (saved / (name + ".gz")).write_bytes(gzip.compress(raw, mtime=0))
        results[case] = record
    (out / "summary.json").write_text(json.dumps(results, indent=2)+"\n")


def verify(root):
    results = json.loads((root / "summary.json").read_text())
    assert list(results) == list(CASES)
    for case in CASES:
        with TemporaryDirectory() as d:
            path = Path(d)
            for name in FILES:
                (path / name).write_bytes(gzip.decompress((root / case / (name + ".gz")).read_bytes()))
            record = check(path, case)
            assert results[case] == record
            print(case, record["both"], *record["registers"])
    print(sha256((root / "summary.json").read_bytes()).hexdigest(), "summary.json")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    p.add_argument("--pack", type=Path, help="working directory containing four complete probe runs")
    args = p.parse_args()
    if args.pack:
        pack(args.pack, args.directory)
    verify(args.directory)
