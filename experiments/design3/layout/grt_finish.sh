#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Continue a local router measurement through the remaining Classic steps.
# A hosted candidate still needs its own full build, precheck and certificate.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
work=$(realpath "${1:?local E1 directory}")
choice=${2:?ndr-none or original}
case "$choice" in
    ndr-none|original|iters5|iters10) ;;
    *) echo "Unknown clock trial" >&2;exit 1 ;;
esac
source "$here/toolchain.sh"
cd "$work/chip"
sha256sum --quiet --check ../evidence/source.sha256
python3 -B "$here/dev4.py" kit "${PDK_ROOT:?use the dev4 kit}" > /dev/null
tag="$choice-post"
out="$PWD/runs/$tag"
test ! -e "$out"
test ! -e "$out.grid"
test ! -e "$out.measurement.json"
python3 -B "$here/grt_read.py" "$work" "$choice" >"$out.measurement.json"
config="src/config_$choice.json"
state=(runs/"$choice"/[0-9]*-openroad-globalrouting/state_out.json)
test "${#state[@]}" = 1
test -s "${state[0]}"
if [[ -n "${GRT_CONTAINER:-}" ]]; then
    invoke=(docker exec -w "$PWD" "$GRT_CONTAINER")
else
    check_dev4 ../evidence
    invoke=(docker run --rm --network none -v "$PDK_ROOT:$PDK_ROOT:ro" -v "$PWD:$PWD" -w "$PWD" "$id")
fi
"${invoke[@]}" python3 -c '
from importlib.resources import files
from librelane import __version__
import sys,yaml
assert __version__=="3.1.0.dev4"
assert yaml.safe_load(files("librelane").joinpath("pdk_hashes.yaml").read_text())["ihp-sg13"]==sys.argv[1]
' "$pdk_ref"
cmd=("${invoke[@]}" python3 -m librelane --manual-pdk --pdk-root "$PDK_ROOT" --pdk ihp-sg13cmos5l --hide-progress-bar -j 4)
mkdir "$out"
date -u +%FT%TZ > "$out.start"
rc=0
"${cmd[@]}" --run-tag "$tag" --force-run-dir "runs/$tag" "$config" \
    --from OpenROAD.CheckAntennas --with-initial-state "$PWD/${state[0]}" > "$out.log" 2>&1 || rc=$?
date -u +%FT%TZ > "$out.end"
echo "$rc" > "$out.exit"
tail -n20 "$out.log"
test "$rc" = 0 || exit "$rc"
python3 -B - "$out/resolved.json" "runs/$choice/resolved.json" <<'PY'
import json,sys
with open(sys.argv[1]) as after, open(sys.argv[2]) as before:
    if json.load(after)!=json.load(before):
        raise ValueError("Changed resolved settings in the continuation")
PY
sha256sum --quiet --check ../evidence/source.sha256

# Run the independent checks against this job's own final output.
python3 -B "$here/grid.py" prepare "$out" "$out.inputs"
mkdir "$out.grid"
"${cmd[@]}" --run-tag "$tag-grid" --force-run-dir "$out.grid" "$config" \
    --from Mimic.CheckPowerGrid --to Mimic.CheckPowerGrid \
    --with-initial-state "$out.inputs/state.json" >"$out.grid.log" 2>&1
python3 -B "$here/grid.py" check "$out" "$out.grid" | tee "$out.grid.json"
maps=(verif/layout/*.supply.json)
def=("$out"/final/def/*.def)
test "${#def[@]}" = 1
python3 -B verif/netlist/check_latches.py "$out"/final/nl/*.nl.v | tee "$out.latches.log"
python3 -B verif/layout/macro_supply.py check "${def[0]}" "${maps[@]}" | tee "$out.supply.log"
python3 -B verif/layout/macro_supply.py drc "${def[0]}" "$out"/*-magic-drc/reports/drc.magic.rpt "${maps[@]}" | tee "$out.drc.log"
python3 -B verif/layout/macro_supply.py overlaps "${def[0]}" "$out"/*-magic-spiceextraction/feedback.txt "${maps[@]}" | tee "$out.overlaps.log"
python3 -B "$here/clock_local.py" "$work" "$choice" --finished >"$out.timing.json"
