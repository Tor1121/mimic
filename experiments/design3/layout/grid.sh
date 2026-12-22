#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Run once with the very database and constraints used for STA, no old counters.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
source "$here/toolchain.sh"
folder=$(realpath "${1:?trial directory}")
export PDK_ROOT="${PDK_ROOT:-$folder/pdks/$pdk_ref}"
pdk=ihp-sg13cmos5l
test -s "$PDK_ROOT/$pdk/libs.tech/librelane/config.tcl"
cd "$folder/chip"
test ! -e runs/grid
test ! -e grid-input
config=src/config_merged.json
if [[ -f reserve.json ]]; then config=reserve.json; fi
python3 -B "$here/grid.py" prepare runs/wokwi grid-input
mkdir runs/grid
docker run --rm --network none -v "$PDK_ROOT:$PDK_ROOT:ro" -v "$PWD:$PWD" -w "$PWD" \
    "$image_id" python3 -m librelane --manual-pdk --pdk-root "$PDK_ROOT" --pdk "$pdk" \
    --run-tag grid --force-run-dir runs/grid --hide-progress-bar -j 4 "$config" \
    --from Mimic.CheckPowerGrid --to Mimic.CheckPowerGrid \
    --with-initial-state "$PWD/grid-input/state.json" >../evidence/grid.log 2>&1
python3 -B "$here/grid.py" check runs/wokwi runs/grid | tee ../evidence/grid.json
