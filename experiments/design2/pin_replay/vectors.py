"""Build the pin driver input from model clocks already verified by the RTL."""
import argparse
from collections import Counter
import gzip
import hashlib
from io import StringIO
import json
from pathlib import Path

from episode import commands, exercise, phase_gap


class Writer:
    """Pack repeated clocks into one row without changing their duration."""
    def __init__(self):
        self.trace = StringIO()
        self.pending = None
        self.count = 0

    def flush(self):
        if self.pending:
            self.trace.write(f"{self.count} {self.pending}\n")
            self.pending = None
            self.count = 0

    def __call__(self, value, mid, expected):
        row = f"{value:04x} {mid:04x} {int(expected is not None)}"
        out, oe = expected or (0, 0)
        row += f" {out:04x} {oe:02x}"
        if row != self.pending:
            self.flush()
        self.pending = row
        self.count += 1

    def text(self):
        self.flush()
        return self.trace.getvalue()


def check(row, folder, cases):
    digest = row["stream_sha256"]
    recorded = gzip.decompress((folder / (digest + ".gz")).read_bytes())
    if hashlib.sha256(recorded).hexdigest() != digest:
        raise ValueError("Changed replay file")
    if (row["case"], len(recorded) // 16, digest) not in cases:
        raise ValueError("No matching passing replay")
    ops = list(commands(recorded))
    if len(ops) != row["writes_and_reads"] or ops[-1][-1] != row["start_index"]:
        raise ValueError("Different programming sequence")
    writer = Writer()
    gap = row.get("gap", 0)
    if gap and phase_gap(recorded) != gap:
        raise ValueError("Clock divider alignment changed")
    counts = exercise(recorded, writer, gap=gap, lend=row.get("lend", False))
    if any(v != row[k] for k, v in counts.items()):
        raise ValueError("Different activity")
    data = writer.text()
    if hashlib.sha256(data.encode()).hexdigest() != row["vectors_sha256"]:
        raise ValueError("Pin intervals changed")
    return data, counts


def generate(manifest, folder, dest, indexes=None):
    rows = json.loads(manifest.read_bytes())
    cases = {tuple(json.loads(s)) for s in (folder / "cases.jsonl").read_text().splitlines()}
    if indexes is not None:
        if any(i < 0 or i >= len(rows) for i in indexes):
            raise ValueError("Index outside manifest")
        rows = [rows[i] for i in indexes]
    if not rows or len({r["stream_sha256"] for r in rows}) != len(rows):
        raise ValueError("Missing or repeated input clocks")
    totals = Counter()
    with dest.open("x") as out:
        print(len(rows), file=out)
        for i, row in enumerate(rows):
            data, counts = check(row, folder, cases)
            totals.update({k: v for k, v in counts.items() if k != "enables"})
            print(i, data.count("\n"), counts["measured"], file=out)
            out.write(data)
        print(-1, file=out)
    print(len(rows), "cases", dict(totals), hashlib.sha256(dest.read_bytes()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="streams saved by record.py")
    parser.add_argument("--manifest", type=Path, default=Path(__file__).with_name("manifest.json"))
    parser.add_argument("--indexes", type=int, nargs="+")
    opts = parser.parse_args()
    generate(opts.manifest, opts.folder, Path("vectors.txt"), opts.indexes)
