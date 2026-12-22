#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Same fresh final grid check as the C2 build, from a standalone build root.
set -euo pipefail
prev=$(realpath "$(dirname "$0")/../design2")
pdk=$(realpath "${PDK_ROOT:?pinned process kit root}")
image=sha256:262e41929dc9146ea00a05c6131d33195e2e52416b29c0867fd1114bbc926190
config=src/config_merged.json
if [[ -f reserve.json ]]; then config=reserve.json; fi
test ! -e runs/grid
python3 -B "$prev/reserve/grid.py" prepare runs/wokwi grid-input
mkdir runs/grid
docker run --rm --network none -v "$pdk:$pdk:ro" -v "$PWD:$PWD" -w "$PWD" \
    "$image" python3 -m librelane --manual-pdk --pdk-root "$pdk" --pdk ihp-sg13cmos5l \
    --run-tag grid --force-run-dir runs/grid --hide-progress-bar -j 4 "$config" \
    --from Mimic.SRAMCheckPowerGrid --to Mimic.SRAMCheckPowerGrid \
    --with-initial-state "$PWD/grid-input/state.json" >grid.log 2>&1
python3 -B "$prev/reserve/grid.py" check runs/wokwi runs/grid | tee grid.json
