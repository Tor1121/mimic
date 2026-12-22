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
PREPARE_ONLY=1 bash "$here/build.sh" "$work" "$tools" "$density" "$variant"
python3 -B "$here/delay.py" "$base" "$work" "$@"
image=ghcr.io/librelane/librelane@sha256:95c84e53d1859d0c2a1a766038679845b0cfd215d317785880c909d949818e07
id=sha256:262e41929dc9146ea00a05c6131d33195e2e52416b29c0867fd1114bbc926190
test -s "${PDK_ROOT:?use the pinned PDK}/ihp-sg13cmos5l/libs.tech/librelane/config.tcl"
case "$variant" in
    two-dev4) source "$here/../../two_crc/dev4/toolchain.sh"; verify_dev4_pdk >"$work/evidence/pdk.txt" ;;
    two|two-rim) echo "Refusing a new hold layout on rc1" >&2; exit 2 ;;
esac
if ! docker image inspect "$id" >/dev/null 2>&1; then docker pull "$image"; fi
docker image inspect --format '{{.Id}}' "$id" | tee "$work/evidence/image.txt"
test "$(cat "$work/evidence/image.txt")" = "$id"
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
