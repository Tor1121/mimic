#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Reopen a captured E1 database. Neither run updates a placed or routed view.
set -euo pipefail
lab=$(realpath "$(dirname "$0")")
source "$lab/toolchain.sh"
manifest=$(realpath "${1:?saved input manifest}")
dest="$PWD/guide-data"
proof="$PWD/guide-estimate"
mkdir "$proof"
router=$(python3 -B "$lab/guide_margin.py" "$dest" --fetch "$manifest")
unset GH_TOKEN
case "$router" in groups8-m1-s7|groups8-s7) ;; *) echo "Unexpected guide input"; exit 2 ;; esac
PREPARE_ONLY=1 bash "$lab/build.sh" trial tools3 49 e1 original "$router"
export PDK_ROOT="$PWD/trial/pdks/$pdk_ref"
mkdir -p "$(dirname "$PDK_ROOT")"
bash "$lab/install_pdk.sh" "$PDK_ROOT"
check_dev4 trial/evidence
cp "$manifest" "$proof/inputs.json"
# The archive checks also use design2/measure.py and design3/checks.
older=$(realpath "$lab/../../design2")
current=$(realpath "$lab/..")
test -s "$older/measure.py"
test -s "$current/checks/archives.py"
docker run --rm --network none -v "$older:$older:ro" -v "$current:$current:ro" \
    -v "$PWD/trial:$PWD/trial:ro" \
    -v "$dest:$dest:ro" -v "$proof:$proof" -w "$lab" "$image_id" \
    python3 -B guide_margin.py "$dest" --work "$PWD/trial" --out "$proof" \
    > "$proof/log" 2>&1 || { tail -n 35 "$proof/log"; exit 1; }
grep '^ESTIMATE ' "$proof/log"
test -s "$proof/0.25.json" && test -s "$proof/0.35.json"
# Independent three-corner reads of the saved input. The capture remains read-only.
docker run --rm --network none -v "$older:$older:ro" -v "$current:$current:ro" \
    -v "$PWD/trial:$PWD/trial:ro" \
    -v "$dest:$dest:ro" -v "$proof:$proof" -w "$lab" "$image_id" \
    python3 -B saved_clocks.py "$PWD/trial" "$dest" "$proof" \
    > "$proof/clock.log" 2>&1 || { tail -n 40 "$proof/clock.log"; exit 1; }
grep -E '^(DATABASE|SAVED CLOCKS) ' "$proof/clock.log"
test -s "$proof/clocks.json"
