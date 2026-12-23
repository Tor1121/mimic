#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Test one completed placement only through the first global route.
set -euo pipefail
here="$(dirname "$(realpath "$0")")"
work=$(realpath "${1:?E1 workspace}")
trial=$(realpath "${2:?completed solver trial directory}")
pins=${3:?initial solver cutoff or placement name}
case "$pins" in
    150|257|groups8|strips8) config=src/config_ndr-none.json ;;
    signal-m1) config=src/config_place-signal-m1.json ;;
    *) exit 2 ;;
esac
source "$here/../toolchain.sh"
cd "$work/chip"
sha256sum --quiet --check ../evidence/source.sha256
python3 -B "$here/../dev4.py" kit "${PDK_ROOT:?use the dev4 kit}" >/dev/null
state=$(python3 -B "$here/initial_route.py" "$work" "$trial" "$pins")
test -s "$state"
if [[ -n "${GRT_CONTAINER:-}" ]]; then
    invoke=(docker exec -w "$PWD" "$GRT_CONTAINER")
else
    check_dev4 ../evidence
    invoke=(docker run --rm --network none -v "$PDK_ROOT:$PDK_ROOT:ro" \
            -v "$PWD:$PWD" -v "$trial:$trial" -w "$PWD" "$id")
fi
"${invoke[@]}" python3 -c '
from importlib.resources import files
from librelane import __version__
import hashlib,sys,yaml
from pathlib import Path
assert __version__=="3.1.0.dev4"
assert yaml.safe_load(files("librelane").joinpath("pdk_hashes.yaml").read_text())["ihp-sg13"]==sys.argv[1]
lef=Path(sys.argv[2])/"ihp-sg13cmos5l/libs.ref/sg13cmos5l_sram/lef/RM_IHPSG13_1P_1024x16_c2_bm_bist.lef"
assert hashlib.sha256(lef.read_bytes()).hexdigest()=="a3eb8384eb52222fddc36d042a2fef81deb6f048fd7b825ad91e3cae00179d0a"
' "$pdk_ref" "$PDK_ROOT"
out="$trial/ordinary"
test ! -e "$out.log"
mkdir "$out"
date -u +%FT%TZ >"$out.start"
rc=0
"${invoke[@]}" python3 -c 'import os,sys;os.nice(13);os.execv(sys.executable,[sys.executable,*sys.argv[1:]])' \
    -m librelane --manual-pdk --pdk-root "$PDK_ROOT" --pdk ihp-sg13cmos5l \
    --run-tag "init$pins" --force-run-dir "$out" --hide-progress-bar -j 4 "$config" \
    --from Odb.WriteVerilogHeader --to OpenROAD.GlobalRouting --with-initial-state "$state" \
    >"$out.log" 2>&1 || rc=$?
date -u +%FT%TZ >"$out.end"
echo "$rc" >"$out.exit"
tail -n 8 "$out.log"
test "$rc" = 0 || exit "$rc"
sha256sum --quiet --check ../evidence/source.sha256
python3 -B "$here/initial_route.py" "$work" "$trial" "$pins" --after >"$out.json"
