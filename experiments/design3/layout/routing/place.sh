#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Screen a single placement variable. The result is a pin count, never signoff.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
work=$(realpath "${1:?49 percent E1 workspace}")
trial=${2:?retain, later or signal-m1}
case "$trial" in
    retain|later|signal-m1) ;;
    *) exit 2 ;;
esac
source "$here/../toolchain.sh"
cd "$work/chip"
name="place-$trial"
out="$PWD/runs/$name"
cfg="src/config_$name.json"
test ! -e "$out"
test ! -e "$cfg"
test "$(cat runs/base.exit)" = 0
sha256sum --quiet --check ../evidence/source.sha256
python3 -B "$here/../dev4.py" kit "${PDK_ROOT:?use the selected dev4 kit}" >/dev/null
previous=(runs/base/*-odb-applydeftemplate/state_out.json)
test "${#previous[@]}" = 1
cmp "$previous" runs/base/*-openroad-globalplacement/state_in.json
python3 -B - "$here/.." "$trial" "$cfg" "$previous" <<'PY'
import sys
from pathlib import Path
import json
sys.path.insert(0,sys.argv[1])
import dev4
from grt_profile import FLOOR
from restore import load,require

evidence=Path("../evidence")
root=Path(".")
require(dev4.fingerprint(root)==load(evidence/"flow-inputs.json"),"Changed flow")
variant=load(evidence/"identity.json")["variants"]["e1"]
require([s.split()[-1] for s in (evidence/"stage.txt").read_text().splitlines()][-2:]==
        [variant["tree"],variant["src"]],"Unexpected circuit")
a=load(evidence/"config_merged.json")
require(load(root/"src/config_ndr-none.json")==a|{"CTS_APPLY_NDR":"none"},"Changed ordinary profile")
require(a["PL_TARGET_DENSITY_PCT"]==49 and a["PL_TIMING_DRIVEN"] is True,"Unexpected placement")
placement=load(root/"runs/ndr-none/resolved.json")
dev4.validate(placement,resolved=True,classify=True)
require(placement["PL_ROUTABILITY_DRIVEN"] is True,"Routability feedback required")
inputs=load(Path(sys.argv[4]))
require(inputs["metrics"]["design__power_grid_violation__count"]==0,"Grid not checked")
for k in ("nl","pnl","sdc","def","odb"):
    require(Path(inputs[k]).is_file(),"Missing input "+k)
patch={"retain":{"PL_KEEP_RESIZE_BELOW_OVERFLOW":0.30},
       "signal-m1":FLOOR,
       "later":{"PL_ROUTABILITY_OVERFLOW_THRESHOLD":0.21}}[sys.argv[2]]
require(all(placement[k]=={"RT_MIN_LAYER":"Metal2"}.get(k) and k not in a for k in patch),
        "Nondefault placement")
b=a|{"CTS_APPLY_NDR":"none"}|patch
dev4.validate(b,classify=True)
with Path(sys.argv[3]).open("x") as f:
    print(json.dumps(b,indent=2),file=f)
PY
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
mkdir "$out"
sha256sum "$previous" >"$out.inputs"
date -u +%FT%TZ >"$out.start"
rc=0
# Leave CPU priority to the two clock comparisons.
"${invoke[@]}" python3 -c 'import os,sys;os.nice(12);os.execv(sys.executable,[sys.executable,*sys.argv[1:]])' \
    -m librelane --manual-pdk --pdk-root "$PDK_ROOT" --pdk ihp-sg13cmos5l \
    --run-tag "$name" --force-run-dir "$out" --hide-progress-bar -j 4 "$cfg" \
    --from OpenROAD.GlobalPlacement --to OpenROAD.GlobalPlacement \
    --with-initial-state "$PWD/$previous" >"$out.log" 2>&1 || rc=$?
date -u +%FT%TZ >"$out.end"
echo "$rc" >"$out.exit"
tail -n 7 "$out.log"
test "$rc" = 0 || exit "$rc"
sha256sum --quiet --check "$out.inputs"
sha256sum --quiet --check ../evidence/source.sha256
cmp "$previous" "$out"/*-openroad-globalplacement/state_in.json
python3 -B - "$here/.." "$out" "$cfg" <<'PY'
from pathlib import Path
import sys
sys.path.insert(0,sys.argv[1])
import dev4
from restore import load,require
a=load(Path("runs/ndr-none/resolved.json"))
b=load(Path(sys.argv[2])/"resolved.json")
dev4.validate(b,resolved=True,classify=True)
expected=load(Path(sys.argv[3]))
baseline=load(Path("src/config_ndr-none.json"))
delta={k:v for k,v in expected.items() if k not in baseline}
from grt_profile import FLOOR
require((len(delta)==1 or delta==FLOOR) and baseline|delta==expected and a|delta==b,
        "Unexpected change to resolved inputs")
print(delta)
PY
mkdir "$out/measure"
cp "$here"/{place_read.py,cuts.py,e1-49-ndr-none-cuts.json,e1-49-cut-history.json} "$out/measure/"
"${invoke[@]}" openroad -no_init -no_splash -exit -python "$out/measure/place_read.py"
