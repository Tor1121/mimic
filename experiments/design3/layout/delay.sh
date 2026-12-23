#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Run after restore.py with the database and timing-path archives.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
prev=$(realpath "$here/../../design2")
base=$(realpath "${1:?restored ordinary route}")
work=$(realpath -m "${2:?second working directory}")
tools=$(realpath "${3:?support tools}")
variant=$(cat "$base/evidence/variant.txt")
density=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["requested"])' "$base/evidence/verified.json")
shift 3
source "$here/toolchain.sh"
router=$(python3 -B "$here/grt_profile.py" read "$base/evidence/config_merged.json")
PREPARE_ONLY=1 bash "$here/build.sh" "$work" "$tools" "$density" "$variant" original "$router"
cmp "$work/evidence/toolchain.json" "$base/evidence/toolchain.json"
python3 -B "$here/dev4.py" verify "$base"
python3 -B "$here/delay.py" "$base" "$work" "$@"
test -s "${PDK_ROOT:?use the pinned PDK}/ihp-sg13cmos5l/libs.tech/librelane/config.tcl"
check_dev4 "$work/evidence"
cd "$work/chip"
mkdir -p runs/wokwi
date -u +%FT%TZ > ../evidence/start
rc=0
docker run --rm --network none -v "$PDK_ROOT:$PDK_ROOT:ro" -v "$PWD:$PWD" -w "$PWD" \
    "$id" python3 -m librelane --manual-pdk --pdk-root "$PDK_ROOT" --pdk ihp-sg13cmos5l \
    --run-tag wokwi --force-run-dir runs/wokwi --hide-progress-bar -j 4 reserve.json \
    --from Project.RestoreObstructions --with-initial-state "$PWD/initial.json" > flow.log 2>&1 || rc=$?
date -u +%FT%TZ > ../evidence/end
echo "$rc" > ../evidence/exit.code
tail -n 25 flow.log
if [[ "$rc" != 0 ]]; then exit "$rc"; fi
python3 -B "$prev/reserve/verify.py" "$PWD" "$PWD/runs/wokwi" | tee ../evidence/compare.json
