# SPDX-License-Identifier: Apache-2.0
"""Compare a single mapped machine, independently of the rest of the chip."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

HERE = Path(__file__).resolve().parent


def build(chip, folder):
    src = chip.resolve() / "src"
    lib = Path(os.environ["PDK_ROOT"]) / "ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lib"
    cells = lib / "sg13cmos5l_stdcell_typ_1p20V_25C.lib"
    sm = (src / "mimic_sm.v").read_bytes()
    features = "-set SUPPORT_COMPAT 1" if b"parameter SUPPORT_COMPAT" in sm else ""
    folder.mkdir()
    script = f"""read_liberty -lib {cells}
read_verilog -DMIMIC_IHP_CELLS -I{src} {src}/mimic_sm.v
chparam -set MRX 1 {features} mimic_sm
hierarchy -check -top mimic_sm
synth -flatten -top mimic_sm -noabc
dfflibmap -liberty {cells}
abc -liberty {cells} -D 20833
clean
check -assert
rename -wire
stat -liberty {cells}
write_verilog -noattr -noexpr mapped.v
write_json mapped.json
"""
    (folder / "map.ys").write_text(script)
    with (folder / "map.log").open("w") as f:
        subprocess.run(["yosys", "-Q", "map.ys"], cwd=folder, check=True,
                       stdout=f, stderr=subprocess.STDOUT)
    log = (folder / "map.log").read_text()
    area, = re.findall(r"Chip area for module .*?: ([.0-9]+)", log)
    data = json.loads((folder / "mapped.json").read_bytes())
    gates = [c["type"] for c in data["modules"]["mimic_sm"]["cells"].values()]
    assert gates.count("sg13cmos5l_lgcp_1") == 2
    assert all(t.startswith("sg13cmos5l_") for t in gates)
    stats = dict(name=folder.name, sm_sha256=hashlib.sha256(sm).hexdigest(),
                 tool=data["creator"], logic_um2=float(area), cells=len(gates),
                 ff=sum("_df" in t for t in gates), clock_gates=2)
    print(stats, flush=True)
    (folder / "map.json").write_text(json.dumps(stats, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, help="fresh output directory")
    p.add_argument("chips", type=Path, nargs="+")
    a = p.parse_args()
    a.folder.mkdir(exist_ok=False)
    shutil.copyfile(HERE / "timing.tcl", a.folder / "timing.tcl")
    for name in a.chips:
        build(name, a.folder / name.resolve().name)
