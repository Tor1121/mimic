# SPDX-License-Identifier: Apache-2.0
"""Map the store twice with precisely the same library and constraints."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess

NAME = "RM_IHPSG13_1P_1024x16_c2_bm_bist"


def build(src, folder):
    ref = Path(os.environ["PDK_ROOT"]) / "ihp-sg13cmos5l/libs.ref"
    lib = ref / "sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib"
    folder.mkdir()
    script = f"""read_verilog -lib {src}/{NAME}.v
read_verilog -DMIMIC_SRAM_MACRO -I{src} {src}/mimic_store.v
synth -flatten -top mimic_store -noabc
dfflibmap -liberty {lib}
abc -liberty {lib} -D 20833
read_liberty -lib -ignore_miss_func {lib}
clean
check -assert
rename -wire
stat -liberty {lib}
write_verilog -noattr -noexpr mapped.v
write_json mapped.json
"""
    (folder / "map.ys").write_text(script)
    with (folder / "map.log").open("w") as f:
        subprocess.run(["yosys", "-Q", "map.ys"], cwd=folder, check=True,
                       stdout=f, stderr=subprocess.STDOUT)
    log = (folder / "map.log").read_text()
    area, = re.findall(r"Chip area for module .*?: ([.0-9]+)", log)
    store = json.loads((folder / "mapped.json").read_bytes())["modules"]["mimic_store"]
    cells = [c["type"] for c in store["cells"].values()]
    assert cells.count(NAME) == 1 and all(t.startswith("sg13cmos5l_") or t == NAME for t in cells)
    record = dict(stdcell_area_um2=float(area), cells=len(cells)-1, ram=cells.count(NAME),
                  ff=sum("_df" in t for t in cells))
    print(folder.name, record, flush=True)
    (folder / "map.json").write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("parent", type=Path)
    p.add_argument("trial", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    a.out.mkdir(exist_ok=False)
    for kind in ("parent", "trial"):
        build(getattr(a, kind).resolve() / "src", a.out / kind)
