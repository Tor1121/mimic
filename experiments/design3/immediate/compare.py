# SPDX-License-Identifier: Apache-2.0
"""Summarise all timing groups and bind each isolated map to its RTL."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
CHIP = json.loads((HERE.parent / "identity.json").read_bytes())
CORNERS = {"slow": "1p08V_125C", "typ": "1p20V_25C", "fast": "1p32V_m40C"}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(folder):
    s = json.loads((folder / "map.json").read_bytes())
    name = s.pop("name")
    assert name == folder.name and s["clock_gates"] == 2
    src = CHIP["parent_src"] if name == "a" else CHIP["variants"][name]["src"]
    data = subprocess.check_output(["git", "show", f"{src}:mimic_sm.v"], cwd=HERE)
    assert s["sm_sha256"] == sha256(data).hexdigest()
    assert digest(folder.parent / "timing.tcl") == digest(HERE / "timing.tcl")
    s["src"] = src
    s["sha256"] = {"mapped.v": digest(folder / "mapped.v")}
    groups = ["all", "register", "gate", "pins", "memory"]
    direct = b"input  wire [15:0] direct_instr" in data
    if direct:
        groups.append("direct")
    s["slack_ns"] = {}
    for corner, tag in CORNERS.items():
        path = folder / (corner + ".log")
        log = path.read_text()
        header = f"Timing {corner}_{tag} {s['ff']*2} D pins 128 pin outputs {16*direct} direct inputs"
        assert log.splitlines()[0] == header and not re.search("Warning|Error", log)
        parts = re.split(r"^(\w+) (max|min)$", log, flags=re.MULTILINE)
        results = {}
        for group, mode, body in zip(parts[1::3], parts[2::3], parts[3::3], strict=True):
            slack, = re.findall(r"^\s*(-?[\d.]+)\s+slack \((MET|VIOLATED)\)$", body, re.M)
            assert (float(slack[0]) >= 0) == (slack[1] == "MET")
            assert f"Path Type: {mode}" in body
            key = group + ("_setup" if mode == "max" else "_hold")
            assert key not in results
            results[key] = float(slack[0])
        assert list(results) == [g + "_" + t for t in ("setup", "hold") for g in groups]
        for t in ("setup", "hold"):
            assert results["all_" + t] == min(results[g + "_" + t] for g in groups)
        s["slack_ns"][corner] = results
        s["sha256"][path.name] = digest(path)
    return name, s


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Keep assertions enabled")
    p = ArgumentParser(description=__doc__)
    p.add_argument("folders", type=Path, nargs="+", help="one map directory per variant")
    a = p.parse_args()
    results = dict(read(f.resolve()) for f in a.folders)
    assert len(results) == len(a.folders) and len({s["tool"] for s in results.values()}) == 1
    print(json.dumps(dict(scope="isolated MRX machine with clock gates, 20.833333 ns ideal clock",
                          timing_tcl_sha256=digest(HERE / "timing.tcl"), maps=results), indent=2))
