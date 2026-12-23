"""Make the file split from the pre-replay inventory alone."""
from pathlib import Path
import csv
import sys

HERE = Path(__file__).resolve().parent
with (HERE.parent / 'plan.tsv').open() as source:
    rows = [(n, r) for n, r in enumerate(csv.DictReader(source, delimiter='\t'))
            if r['decision'] == 'select']

seen = {}
out = csv.writer(sys.stdout, delimiter='\t', lineterminator='\n')
out.writerow(['id', 'origin', 'protocol', 'half'])
for origin in ('hardware', 'synthetic', 'unclear'):
    subset = sorted(((n, r) for n, r in rows if r['origin'] == origin),
                    key=lambda item: (item[1]['protocol'], item[1]['sha256'], item[0]))
    for rank, (n, row) in enumerate(subset):
        half = seen.setdefault(row['sha256'], ('choose', 'evaluate')[rank % 2])
        out.writerow([n, origin, row['protocol'], half])
