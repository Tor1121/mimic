#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Same fresh final grid check as the C2 build, from a standalone build root.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
pdk=$(realpath "${PDK_ROOT:?pinned process kit root}")
source "$here/dev4.sh"
config=src/config_merged.json
if [[ -f reserve.json ]]; then config=reserve.json; fi
test ! -e runs/grid
python3 -B "$here/dev4.py" overlaps
python3 -B "$here/grid.py" prepare
mkdir runs/grid
docker run --rm --network none "${image_args[@]}" -v "$pdk:$pdk:ro" -v "$PWD:$PWD" -w "$PWD" \
    "$image" python3 -m librelane --manual-pdk --pdk-root "$pdk" --pdk ihp-sg13cmos5l \
    --run-tag grid --force-run-dir runs/grid --hide-progress-bar -j 4 "$config" \
    --override-config ERROR_ON_ILLEGAL_OVERLAPS=false --only Mimic.CheckPowerGrid \
    --with-initial-state "$PWD/grid-input/state.json" >grid.log 2>&1
python3 -B "$here/grid.py" check | tee grid.json
