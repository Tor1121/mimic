import json, sys
from pathlib import Path
d = next(Path(sys.argv[1]).rglob("46-project-repairrouting"))
m = json.loads((d / "trial-metrics.json").read_text())
for k, v in sorted(m.items()):
    if any(s in k for s in ("timing__", "drc", "wirelength", "utilization", "instance__area", "instance__count", "max_slew", "max_cap", "antenna")):
        print(k, v)
print((d / "repairs.json").read_text()[:1500])
c = json.loads((d / "config.json").read_text())
print({k: v for k, v in c.items() if "DENSITY" in k or "SEED" in k or "DRT" in k or "THREAD" in k})
