"""Final numbers of finished builds. Prints numbers only."""
import json, pathlib, re, sys
root = pathlib.Path(sys.argv[1])
for p in sorted(root.rglob("metrics.csv")) + sorted(root.rglob("metrics.json")):
    print("=" * 10, p)
    t = p.read_text()
    rows = json.loads(t).items() if p.suffix == ".json" else (l.split(",", 1) for l in t.splitlines())
    for k, v in sorted(rows):
        if re.search(r"^timing__(setup|hold)(_r2r)?__(ws|tns)|_vio__count|drc|antenna|lvs|xor|utilization|violation__count|power__total|disconnected|illegal|instance__count$", k):
            print("  ", k, v)
