"""Clamp the input to its initial state, keeping the original duration."""

import csv
from pathlib import Path
import sys
import numpy as np
from management import play
from play import run, read
from score import actual, loadref, grade, fingerprint

work = Path(sys.argv[1]) / "work"
groups = {}
for row in csv.DictReader(open(sys.argv[2]), delimiter="\t"):
    if row["expected"] not in ("-", "0") and int(row["clock"]) <= 40000000:
        groups.setdefault(row["protocol"], []).append(row)

out = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
out.writerow(
    "protocol id original stuck_level expected received result rx_sha256".split()
)
for k, group in sorted(groups.items()):
    row = min(
        group,
        key=lambda r: (
            r["outcome"] != "full",
            r["outcome"] != "part",
            int(r["cycles"]),
        ),
    )
    f = work / (row["id"] + ".npz")
    config, t, v = read(f)
    assert len(v) > 1
    want = [x for _, x in loadref(f.with_suffix(".ref"), k, config, t[-1])]
    held = np.full_like(v, v[0])
    log = play(config, t, held) if k == "mdio" else run(k, config, t, held).decode()
    got = actual(k, [int(line.split()[1]) for line in log.splitlines()[1:]])
    result = grade(got, want)
    if result == "full":
        raise AssertionError(k)
    out.writerow(
        [
            k,
            row["id"],
            row["outcome"],
            v[0],
            len(want),
            len(got),
            result,
            fingerprint(got),
        ]
    )
    sys.stdout.flush()
