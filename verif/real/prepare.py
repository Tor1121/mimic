from pathlib import Path
import sys
import numpy as np
from signals import extract
from fetch import rows

root = Path(sys.argv[1])
work = root / "work"
work.mkdir(exist_ok=True)
for n, r in enumerate(rows()):
    if r["decision"] != "select" or r["protocol"] not in sys.argv[2:]:
        continue
    dest = work / f"{n}.npz"
    if dest.exists():
        continue
    try:
        config, t, v = extract(root / "sigrok-dumps" / r["path"], r["protocol"])
        np.savez(dest, config=str(config), t=t, v=v)
        print(n, r["path"], config, len(v), np.percentile(np.diff(t), 10), flush=True)
    except Exception as e:
        print("FAIL", n, r["path"], repr(e), flush=True)
