#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Mapped core, black-box SRAM, same liberty and optimizer for each side.
set -euo pipefail
lib=${PDK_ROOT:?}/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib
map=$PDK_ROOT/ihp-sg13cmos5l/libs.tech/librelane/sg13cmos5l_stdcell/latch_map.v
root=$(realpath "$1")
mkdir "$2"
cd "$2"
for chip in e1 base; do
    src=$root/$chip/src
    cat >"$chip.ys" <<SCRIPT
read_liberty -lib $lib
read_verilog -lib $src/RM_IHPSG13_1P_1024x16_c2_bm_bist.v
read_verilog -DMIMIC_IHP_CELLS -DMIMIC_SRAM_MACRO -I$src $src/mimic_*.v
chparam -set LATCH 1 mimic_core
hierarchy -check -top mimic_core
synth -top mimic_core -flatten
opt -purge
dfflibmap -liberty $lib
techmap -map $map
simplemap
abc -liberty $lib
opt_clean -purge
check -assert
tee -o $chip.stat stat -liberty $lib
write_json $chip.json
SCRIPT
    yosys -q -l "$chip.log" "$chip.ys"
done
python3 - <<'PY'
import json
for chip in ("e1", "base"):
    design = json.load(open(chip+".json"))["modules"]["mimic_core"]
    cells = list(design["cells"].values())
    assert sum(c["type"].startswith("RM_IHP") for c in cells) == 1
    pins = [b for c in cells for port in c["connections"].values() for b in port if isinstance(b, int)]
    print(chip, len(cells), "cells including SRAM,", len(set(pins)), "connected signal bits,", len(pins), "pins")
    for line in open(chip+".stat"):
        if "Chip area" in line:
            print(line.strip())
PY
