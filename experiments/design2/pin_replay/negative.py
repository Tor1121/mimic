"""Expect two deliberate mismatches from two copies of the shortest pin interval."""
from pathlib import Path
import sys
import re
from subprocess import run, STDOUT

folder = Path(sys.argv[1]).resolve()
source = (folder / "vectors.txt").read_text().splitlines()
if int(source[0]) < 1:
    raise ValueError("No cases to test")
idx, n, expected = map(int, source[1].split())
if idx != 0:
    raise ValueError("First row missing")

with Path("vectors.txt").open("x") as out:
    print(2, file=out)
    for case, column in enumerate((4, 5)):
        original = source[2:2+n]
        altered = original.copy()
        for i, row in enumerate(original):
            fields = row.split()
            if fields[3] == "1":
                fields[column] = format(int(fields[column], 16) ^ 1, "x")
                altered[i] = " ".join(fields)
                if int(fields[0]) > 1:
                    fields[0] = "1"
                    altered[i] = " ".join(fields)
                    altered.insert(i+1, str(int(row.split()[0])-1) + " " + row.split(" ", 1)[1])
                break
        else:
            raise ValueError("No sample in first case")
        print(case, len(altered), expected, file=out)
        print(*altered, sep="\n", file=out)
    print(-1, file=out)
with Path("wrong.log").open("w") as log:
    proc = run([folder / "obj_dir/Vpin_check"], stdout=log, stderr=STDOUT)
observations = Path("wrong.log").read_text()
for case in range(2):
    if observations.count(f"FAIL case {case}, {expected}/{expected} checked, 1 errors") != 1:
        raise ValueError(observations[:300])
if proc.returncode == 0 or "PASS case" in observations:
    raise ValueError("Expected the checker to reject both changes")
print("Rejected an output mismatch and an enable mismatch, each on exactly one clock.")
