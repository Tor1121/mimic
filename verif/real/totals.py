"""Print report tables from the frozen results."""

import csv
from collections import Counter
import sys

rows = list(csv.DictReader(open(sys.argv[1]), delimiter="\t"))
for field in ("origin", "protocol"):
    print("| Group | Selected | Compared | Full | Part | Wrong | Not read |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for group in sorted({r[field] for r in rows}) + ["All"]:
        subset = [r for r in rows if group == "All" or r[field] == group]
        counts = Counter(r["outcome"] for r in subset)
        compared = sum(
            r["expected"] not in ("-", "0") and int(r["clock"]) <= 40000000
            for r in subset
        )
        print(
            "|",
            group,
            "|",
            len(subset),
            "|",
            compared,
            "|",
            *(str(counts[k]) + " |" for k in ("full", "part", "wrong", "not read"))
        )
    print()
