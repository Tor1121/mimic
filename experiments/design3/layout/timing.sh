#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Bind each wire-delay test to its real gate netlist and nominal routing extraction.
set -euo pipefail
work=$(realpath "${1:?trial}")
base=$(realpath -m "${2:?archive prefix}")
corner="${3:?fast or slow}"
out=$(realpath -m "${4:?output}")
here=$(dirname "$(realpath "$0")")
lab=$(dirname "$here")
chip="$work/chip"
case "$corner" in
    slow) name=nom_slow_1p08V_125C ;;
    fast) name=nom_fast_1p32V_m40C ;;
    *) echo "Expected fast or slow" >&2;exit 1 ;;
esac
mkdir "$out"
repeat="$chip/runs/delay-files"
repeating=0
simulating=0
raw=(run.log stderr.log paths.txt vvp.exit result.json)

save_delay() {
    gzip -nc -- "$1" >"$out/corner.sdf.gz.tmp" &&
        mv "$out/corner.sdf.gz.tmp" "$out/corner.sdf.gz"
}

# Only results/ is uploaded. A failed check may be the first indication that
# a rerun differed, or that VVP stopped before producing its final receipt.
save_partial() {
    local rc=$? file
    local -a candidates
    (( rc != 0 )) || return 0
    set +e
    shopt -s nullglob
    if (( simulating )); then
        for file in "${raw[@]}"; do
            if [[ -f "$work/full/$file" ]]; then cp "$work/full/$file" "$out/"; fi
        done
    fi
    if (( repeating )); then
        for file in state_in.json state_out.json; do
            candidates=("$repeat"/*-openroad-stapostpnr/"$file")
            if (( ${#candidates[@]} == 1 )); then cp "${candidates[0]}" "$out/repeat-$file"; fi
        done
        if [[ ! -f "$out/repeat-state_in.json" ]]; then
            cp "$chip/delay-files-in/state.json" "$out/repeat-state_in.json"
        fi
        candidates=("$repeat/final/sdf/$name/"*.sdf)
        if (( ${#candidates[@]} == 0 )); then
            candidates=("$repeat"/*-openroad-stapostpnr/"$name/"*.sdf)
        fi
        if (( ${#candidates[@]} == 1 )); then save_delay "${candidates[0]}"; fi
    fi
    exit "$rc"
}
trap save_partial EXIT
variant=$(cat "$work/evidence/variant.txt")
cp "$work/evidence/verified.json" "$out/"
inputs=("$work" "$base-reports" "$base-parasitics")
if [[ -d "$base-delays" ]]; then
    files="$base-delays"
    python3 -B "$here/reproduce_sta.py" original "${inputs[@]}" --delays "$files" >"$out/timing.json"
else
    # Earlier layouts kept the final digests and parasitics but not
    # the SDF itself. Repeat only the original static timing step.
    python3 -B "$here/reproduce_sta.py" prepare "${inputs[@]}"
    test ! -e "$repeat"
    repeating=1
    (
        cd "$chip"
        source "$here/toolchain.sh"
        test -s "${PDK_ROOT:?}/ihp-sg13cmos5l/libs.tech/librelane/config.tcl"
        mkdir runs/delay-files
        docker run --rm --network none -v "$PDK_ROOT:$PDK_ROOT:ro" -v "$PWD:$PWD" -w "$PWD" \
            "$image_id" python3 -m librelane --manual-pdk --pdk-root "$PDK_ROOT" --pdk ihp-sg13cmos5l \
            --run-tag delay-files --force-run-dir runs/delay-files --hide-progress-bar -j 4 src/config_merged.json \
            --from OpenROAD.STAPostPNR --to OpenROAD.STAPostPNR \
            --with-initial-state "$PWD/delay-files-in/state.json" >"$out/repeat.log" 2>&1
    )
    files="$repeat/final/sdf"
    python3 -B "$here/reproduce_sta.py" check "${inputs[@]}" >"$out/timing.json"
fi
readarray -t delays < <(find "$files" -type f -path "*/$name/*.sdf")
test "${#delays[@]}" == 1
if (( repeating )); then
    for file in state_in.json state_out.json; do
        cp "$repeat"/*-openroad-stapostpnr/"$file" "$out/repeat-$file"
    done
    save_delay "${delays[0]}"
    repeating=0
fi
readarray -t manifests < <(find "$base-reports" -type f -name final-hashes.json)
test "${#manifests[@]}" == 1
binding=("$out" "$corner" --require-dev4 --manifest "${manifests[0]}" --sdf "${delays[0]}")
python3 -B "$lab/timed/binding.py" "${binding[@]}" --timing-only >"$out/check-input.json"
gate="$chip/runs/wokwi/final/nl/tt_um_tor1121_mimic.nl.v"
actual=("$chip" "$variant" "$gate" "${delays[0]}" "$corner")
test ! -e "$work/full"
simulating=1
python3 -B "$lab/timed/run.py" "${actual[@]}" --keep "$work/full" \
    2> >(tee "$out/compile.log" >&2) | tee "$out/sim.log"
for file in "${raw[@]}"; do cp "$work/full/$file" "$out/"; done
simulating=0
python3 -B "$lab/timed/run.py" "${actual[@]}" --audit "$out" | tee "$out/audit.log"
python3 -B "$here/timed_receipt.py" "$out" "$corner"
python3 -B "$lab/timed/binding.py" "${binding[@]}" >"$out/binding.json"
python3 -B "$lab/timed/word_probe/review.py" "$out" "${delays[0]}" >"$out/word.json"
echo "timed-$corner" >"$out/finished"
