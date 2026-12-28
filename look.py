"""Final numbers of finished builds. Prints numbers only."""
import json, pathlib, re, sys
root = pathlib.Path(sys.argv[1])
for p in sorted(root.rglob("final/metrics.json")):
    print("=" * 10, p)
    t = p.read_text()
    rows = json.loads(t).items() if p.suffix == ".json" else (l.split(",", 1) for l in t.splitlines())
    for k, v in sorted(rows):
        if not re.search("corner|iter:|class:", k):
            print("  ", k, v)
