"""Check scope and replay damaged representatives of each successful retry."""

import csv
import sys
from pathlib import Path
import numpy as np
from play import plan, HERE, read, run
from retry import unpack
from score import loadref, grade


def table(name):
    with (HERE / (name + ".tsv")).open() as f:
        return list(csv.DictReader(f, delimiter="\t"))


results = {int(r["id"]): r for r in table("results")}
assert list(results) == [i for i, r in enumerate(plan) if r["decision"] == "select"]
for n, row in results.items():
    assert all(row[field] == plan[n][field] for field in ["path", "origin", "protocol"])
    if row["outcome"] == "full":
        assert int(row["expected"]) > 0
        assert row["rx_sha256"] == row["ref_sha256"] or row["detail"].startswith(
            "wire full"
        )
diffs = {n for n, row in results.items() if row["rx_sha256"] != row["ref_sha256"]}
assert diffs == {int(r["id"]) for r in table("wire")}
controls = table("damage")
compared = {
    r["protocol"]
    for r in results.values()
    if r["expected"] not in ("0", "-") and int(r["clock"]) <= 40000000
}
assert {r["protocol"] for r in controls} == compared
assert all(r["result"] != "full" for r in controls)
second = table("second")
kinds = {r["protocol"] for r in second}
assert [int(r["id"]) for r in second] == [
    n for n, r in results.items() if r["protocol"] in kinds and r["expected"] != "-"
]
for r in second:
    assert r["original"] == results[int(r["id"])]["outcome"]
for k in sorted(kinds):
    n = min(
        (int(r["id"]) for r in second if r["protocol"] == k and r["retry"] == "full"),
        key=lambda n: int(results[n]["cycles"]),
    )
    f = Path(sys.argv[1]) / "work" / f"{n}.npz"
    config, t, v = read(f)
    want = [x for _, x in loadref(f.with_suffix(".ref"), k, config, t[-1])]
    damaged = run(k, config, t, np.full_like(v, v[0]), second=True)
    got = unpack(k, [int(l.split()[1]) for l in damaged.decode().splitlines()[1:]])
    assert grade(got, want) != "full"
    print(n, k, "lost clean match", len(got), "of", len(want))
