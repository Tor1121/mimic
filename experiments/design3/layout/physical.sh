#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Exact final views, mapped SRAM and an explicit Magic completion marker.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
work=$(realpath "${1:?restored trial}")
out=$(realpath "${2:?output}")
chip="$work/chip"
run="$chip/runs/wokwi"
image_id=sha256:262e41929dc9146ea00a05c6131d33195e2e52416b29c0867fd1114bbc926190
if [[ $(cat "$work/evidence/variant.txt") == two-dev4 ]]; then source "$here/../../two_crc/dev4/toolchain.sh"; verify_dev4_pdk; fi
cd "$chip"
test -s "${PDK_ROOT:?}/ihp-sg13cmos5l/libs.tech/librelane/config.tcl"
macro="$PDK_ROOT/ihp-sg13cmos5l/libs.ref/sg13cmos5l_sram"
maps=(verif/layout/*.supply.json)
test "${#maps[@]}" == 1
map=${maps[0]}
name=$(basename "$map" .supply.json)
sha256sum "$macro/lef/$name.lef" "$macro/gds/$name.gds" "$map" >"$out/supply.sha256"
python3 -B verif/layout/macro_supply.py map --verify "$macro/lef/$name.lef" "$macro/gds/$name.gds" "$map" \
    | tee "$out/map.log"
python3 -B verif/netlist/check_latches.py "$run"/final/nl/*.nl.v | tee "$out/latches.log"
grep -qx '2963 latches' "$out/latches.log"
grep -qx 'PASS' "$out/latches.log"
python3 -B verif/layout/macro_supply.py check "$run"/final/def/*.def "$map" | tee "$out/supply.log"
grep -Eq ': 22 supply stripes on its columns,' "$out/supply.log"
entries=("$run"/*-magic-spiceextraction/feedback.txt)
test "${#entries[@]}" == 1
test -f "${entries[0]}"
python3 -B verif/layout/macro_supply.py overlaps "$run"/final/def/*.def "${entries[0]}" "$map" | tee "$out/overlaps.log"
if [[ $(cat "$work/evidence/variant.txt") == two-dev4 ]]; then
    python3 -B "$here/../../two_crc/dev4/overlaps.py" "$work" | tee "$out/overlaps.json"
    cp "${entries[0]}" "$out/feedback.txt"
else
    grep -q '^0 overlap entries,' "$out/overlaps.log"
fi
mode=$(python3 -B "$here/rules.py" prepare "$work" "$out")
case "$mode" in
    repeat)
        mkdir runs/rules
        docker run --rm --network none -v "$PDK_ROOT:$PDK_ROOT:ro" -v "$PWD:$PWD" -w "$PWD" \
            "$image_id" python3 -m librelane --manual-pdk --pdk-root "$PDK_ROOT" --pdk ihp-sg13cmos5l \
            --run-tag rules --force-run-dir runs/rules --hide-progress-bar -j 4 src/config_merged.json \
            --from Magic.DRC --to Magic.DRC --with-initial-state "$PWD/rules-in.json" >"$out/repeat.log" 2>&1 \
            || { tail -50 "$out/repeat.log"; exit 1; }
        ;;
    original) ;;
    *) echo "No rule input" >&2; exit 1 ;;
esac
python3 -B "$here/rules.py" inspect "$work" "$out" | tee "$out/rules.json"
python3 -B verif/layout/macro_supply.py drc "$run"/final/def/*.def "$out/drc.magic.rpt" "$map" | tee "$out/boxes.log"
grep -q " inside a macro's outline, 0 outside$" "$out/boxes.log"
