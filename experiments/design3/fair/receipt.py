# SPDX-License-Identifier: Apache-2.0
"""Distil two isolated store maps and all six OpenSTA reports."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re


def read(folder):
    stats = json.loads((folder / "map.json").read_bytes())
    assert stats["ram"] == 1
    names = {"slow": "1p08V_125C", "typ": "1p20V_25C", "fast": "1p32V_m40C"}
    version, = re.findall(r"^Yosys (.+)$", (folder / "map.log").read_text(), re.M)
    stats["yosys"] = version
    stats["slack_ns"] = {}
    stats["sha256"] = {}
    for corner, tag in names.items():
        path = folder / (corner + ".log")
        log = path.read_text()
        assert log.startswith(f"Timing {corner}_{tag} 7 grant destinations ")
        assert "Error" not in log and "Warning" not in log
        labels = re.findall(r"^(store|grant|page_pins) (max|min)$", log, re.M)
        assert labels == [(n, r) for r in ("max", "min") for n in ("store", "grant", "page_pins")]
        times = re.findall(r"^\s*(-?\d+\.\d+)\s+slack \((MET|VIOLATED)\)$", log, re.M)
        assert len(times) == len(labels) and all((float(t) >= 0) == (s == "MET") for t, s in times)
        stats["slack_ns"][corner] = {
            n + ("_setup" if r == "max" else "_hold"): float(t)
            for (n, r), (t, _) in zip(labels, times)
        }
        stats["sha256"][path.name] = sha256(path.read_bytes()).hexdigest()
    return stats


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Use assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    identity = json.loads((Path(__file__).resolve().parents[1] / "identity.json").read_bytes())
    parent, fair = (read(args.folder / f) for f in ("parent", "trial"))
    assert parent["yosys"] == fair["yosys"] and parent["ff"] + 1 == fair["ff"]
    parent["src"] = identity["parent_src"]
    fair["src"] = identity["variants"]["fair"]["src"]
    print(json.dumps(dict(scope="isolated store, ideal clock, 20.833333 ns, before layout",
                          parent=parent, fair=fair), indent=2))
