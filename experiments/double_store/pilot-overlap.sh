#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Replay only the pilot's deferred metric checker, preserving its original run.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
stage=$(realpath "${1:?staged wide tree with updated checker}")
source "$here/dev4.sh"
test -s exit.code
test -s runs/wokwi/final/metrics.json
test -s runs/wokwi/*-magic-spiceextraction/state_out.json
test ! -e runs/overlap
python3 -B "$here/dev4.py" resolved
grep -q '"ERROR_ON_ILLEGAL_OVERLAPS": true' runs/wokwi/resolved.json
mkdir -p audit/verif/layout
cp "$stage/verif/layout/macro_supply.py" audit/verif/layout/
design=$PWD
if [[ $PWD == /workspace/ds-dev4-resume ]]; then
    design=/workspace/ds-dev4-first
    cmp "$design/runs/wokwi/resolved.json" runs/wokwi/resolved.json
    cmp "$design/src/config_merged.json" src/config_merged.json
    image_args+=(-v "$design:$design:ro")
fi
mkdir runs/overlap
docker run --rm --network none "${image_args[@]}" -v "$pdk:$pdk:ro" -v "$PWD:$PWD" -w "$design" \
    "$image" python3 -m librelane --manual-pdk --pdk-root "$pdk" --pdk ihp-sg13cmos5l \
    --run-tag overlap --force-run-dir "$PWD/runs/overlap" --hide-progress-bar -j 1 src/config_merged.json \
    --override-config ERROR_ON_ILLEGAL_OVERLAPS=false --only Checker.IllegalOverlap \
    --with-initial-state "$PWD"/runs/wokwi/*-magic-spiceextraction/state_out.json >overlap-replay.log 2>&1
python3 -B "$here/dev4.py" overlaps | tee overlaps.log
