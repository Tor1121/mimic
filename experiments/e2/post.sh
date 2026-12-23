#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# One warmed, network-isolated dev4 container for fresh grid and KLayout.
# Run in a local Python environment with the support precheck dependencies.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
layout="$here/../design3/layout"
source "$layout/toolchain.sh"
work=$(realpath "${1:?trial}")
container=${2:?dev4 container}
export PDK=ihp-sg13cmos5l PYTHONDONTWRITEBYTECODE=1
: "${PDK_ROOT:?}"
test "$(docker inspect --format '{{.Image}}' "$container")" = "$image_id"
test "$(docker inspect --format '{{.HostConfig.NetworkMode}}' "$container")" = none
chip=$work/chip
meta=$work/evidence
out=$meta/physical
run=$chip/runs/wokwi
cd "$chip"
test "$(cat "$meta/exit.code")" = 0
test ! -e runs/grid
test ! -e grid-input
python3 -B "$here/physical.py" "$work" source
read -r version revision < "$meta/selection.txt"
test "$version" = 3.1.0.dev4
test "$revision" = "$pdk_ref"
printf '%s\n' "$revision" > "$meta/pdk.txt"
python3 -B "$layout/grid.py" prepare runs/wokwi grid-input
mkdir runs/grid
configuration=src/config_merged.json
if [[ -f "$meta/selection.json" ]]; then configuration=reserve.json; fi
docker exec -w "$chip" "$container" python3 -m librelane --manual-pdk \
    --pdk-root "$PDK_ROOT" --pdk "$PDK" --run-tag grid --force-run-dir runs/grid \
    --hide-progress-bar -j 4 "$configuration" --from Mimic.CheckPowerGrid \
    --to Mimic.CheckPowerGrid --with-initial-state "$chip/grid-input/state.json" \
    >"$meta/grid.log" 2>&1
python3 -B "$layout/grid.py" check runs/wokwi runs/grid | tee "$meta/grid.json"
python3 -B "$layout/collect.py" "$work"
python3 -B "$here/physical.py" "$work" views >"$meta/verified.json"
mkdir "$out"
macro=$PDK_ROOT/$PDK/libs.ref/sg13cmos5l_sram
maps=(verif/layout/*.supply.json)
test "${#maps[@]}" = 1
map=${maps[0]}
name=$(basename "$map" .supply.json)
sha256sum "$macro/lef/$name.lef" "$macro/gds/$name.gds" "$map" >"$out/supply.sha256"
python3 -B verif/layout/macro_supply.py map --verify "$macro/lef/$name.lef" "$macro/gds/$name.gds" "$map" \
    | tee "$out/map.log"
python3 -B "$here/latches.py" "$chip" "$run"/final/nl/*.nl.v | tee "$out/latches.log"
python3 -B verif/layout/macro_supply.py check "$run"/final/def/*.def "$map" | tee "$out/supply.log"
grep -Eq ': 22 supply stripes on its columns,' "$out/supply.log"
entries=("$run"/[0-9]*-magic-spiceextraction/feedback.txt)
test "${#entries[@]}" = 1
test -f "${entries[0]}"
python3 -B verif/layout/macro_supply.py overlaps "$run"/final/def/*.def "${entries[0]}" "$map" | tee "$out/overlaps.log"
cmp "$meta/overlaps.log" "$out/overlaps.log"
cp "${entries[0]}" "$out/feedback.txt"
gzip -nc "$run"/final/def/*.def >"$out/checked.def.gz"
test "$(python3 -B "$layout/rules.py" prepare "$work" "$out")" = original
python3 -B "$layout/rules.py" inspect "$work" "$out" | tee "$out/rules.json"
python3 -B verif/layout/macro_supply.py drc "$run"/final/def/*.def "$out/drc.magic.rpt" "$map" | tee "$out/boxes.log"
grep -q " inside a macro's outline, 0 outside$" "$out/boxes.log"
bash "$here/precheck.sh" "$work" "$container"
python3 -B "$here/physical.py" "$work" review | tee "$meta/e2.json"
