#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Run once with the very database and constraints used for STA, no old counters.
set -euo pipefail
prev=$(realpath "$(dirname "$0")/../../design2")
folder=$(realpath "${1:?trial directory}")
image_id=sha256:262e41929dc9146ea00a05c6131d33195e2e52416b29c0867fd1114bbc926190
pdk_ref=e73adb4045731ddec21634146d536380057f6a26
grid_step=Mimic.SRAMCheckPowerGrid
variant=$(cat "$folder/evidence/variant.txt")
if [[ $variant == two-dev4 ]]; then source "$prev/../two_crc/dev4/toolchain.sh"; fi
export PDK_ROOT="${PDK_ROOT:-$folder/pdks/$pdk_ref}"
if [[ $variant == two-dev4 ]]; then verify_dev4_pdk | cmp - "$folder/evidence/pdk.txt"; fi
pdk=ihp-sg13cmos5l
test -s "$PDK_ROOT/$pdk/libs.tech/librelane/config.tcl"
cd "$folder/chip"
test ! -e runs/grid
test ! -e grid-input
config=src/config_merged.json
if [[ -f reserve.json ]]; then config=reserve.json; fi
python3 -B "$prev/reserve/grid.py" prepare runs/wokwi grid-input
mkdir runs/grid
docker run --rm --network none -v "$PDK_ROOT:$PDK_ROOT:ro" -v "$PWD:$PWD" -w "$PWD" \
    "$image_id" python3 -m librelane --manual-pdk --pdk-root "$PDK_ROOT" --pdk "$pdk" \
    --run-tag grid --force-run-dir runs/grid --hide-progress-bar -j 4 "$config" \
    --from "$grid_step" --to "$grid_step" \
    --with-initial-state "$PWD/grid-input/state.json" >../evidence/grid.log 2>&1
python3 -B "$prev/reserve/grid.py" check runs/wokwi runs/grid | tee ../evidence/grid.json
