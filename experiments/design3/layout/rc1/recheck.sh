#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Rebuild a database from the finished DEF. No existing ODB enters this flow.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
source "$here/../toolchain.sh"
build=$(realpath "${1:?finished layout}")
old=$(realpath "${2:?original evidence}")
tools=$(realpath "${3:?pinned tools}")
out="$PWD/review"
rev=d0daca0f856674aab1d52c2136b1fc9a7241882a
mode=()
case "${4:-}" in
    "") ;;
    --release|--diagnostic-release) mode=("$4") ;;
    *) exit 2 ;;
esac
mkdir "$out" engine
python3 -B "$here/verify_bundle.py" "$build" "$old" "${mode[@]}" | tee "$out/views.before"
git archive "$rev" | tar -x -C engine
test "$(git -C "$tools" rev-parse HEAD)" = a329b99ef7e38e8c7953c06e2a02fb94bf67dbdd
mkdir engine/tt
git -C "$tools" archive HEAD | tar -x -C engine/tt
printf '%s\n' "$rev" >"$out/recheck-revision"
export PDK_ROOT="$PWD/$pdk_ref" PDK=ihp-sg13cmos5l
bash "$here/../install_pdk.sh" "$PDK_ROOT"
check_dev4 "$out"
cd engine
./tt/tt_tool.py --create-user-config --pdk "$PDK"
python3 -B flow/recheck.py prepare "$build" | tee "$out/prepare.log"
python3 -B - <<'PY'
import json
from pathlib import Path
cfg = json.loads(Path("src/config_recheck.json").read_bytes())
assert cfg["meta"]["flow"] == ["Mimic.LoadLayout", "Mimic.CheckPowerGrid", "OpenROAD.IRDropReport",
                                "Magic.SpiceExtraction", "Netgen.LVS", "Checker.LVS"]
assert cfg["ERROR_ON_ILLEGAL_OVERLAPS"] is False
state = json.loads(Path("recheck/state.json").read_bytes())
assert set(state)=={"def","gds","nl","pnl","sdc","spef","metrics"} and state["metrics"]=={}
PY
mkdir -p runs/wokwi
cp src/config_recheck.json recheck/state.json "$out/"
date -u +%FT%TZ >"$out/start"
rc=0
docker run --rm --network none -v "$build:$build:ro" -v "$PDK_ROOT:$PDK_ROOT:ro" -v "$PWD:$PWD" -w "$PWD" \
    "$image_id" python3 -m librelane --manual-pdk --pdk-root "$PDK_ROOT" --pdk "$PDK" \
    --run-tag wokwi --force-run-dir runs/wokwi --hide-progress-bar -j 4 \
    --with-initial-state recheck/state.json src/config_recheck.json >"$out/flow.log" 2>&1 || rc=$?
date -u +%FT%TZ >"$out/end"
tail -40 "$out/flow.log"
status=0
python3 -B flow/recheck.py report "$build" 2>&1 | tee "$out/report.log" || status=$?
python3 -B "$here/verify_bundle.py" "$build" "$old" "${mode[@]}" | tee "$out/views.after"
cmp "$out/views.before" "$out/views.after"
test "$rc" = 0 && test "$status" = 0 || exit 1
python3 -B - "$here/.." <<'PY'
import sys, json, re
from pathlib import Path
from decimal import Decimal
sys.path.insert(0,sys.argv[1])
import grid
root = Path("runs/wokwi")
cfg = json.loads((root/"resolved.json").read_bytes())
assert cfg["meta"]["librelane_version"]=="3.1.0.dev4"
g, = root.glob("*-mimic-checkpowergrid/state_out.json")
assert json.loads(g.read_bytes())["metrics"]["design__power_grid_violation__count"]==0
ir, = root.glob("*-openroad-irdropreport/state_out.json")
m = json.loads(ir.read_bytes())["metrics"]
drops = {}
for block in (ir.parent/"irdrop.rpt").read_text().split("+ analyze_power_grid -net ")[1:]:
    net = block.split()[0]
    assert net in grid.NETS and net not in drops
    grid.rail(block,net)
    value, = re.findall(r"^Worstcase IR drop:\s+([\de.+-]+) V\s*$",block,re.M)
    drops[net] = float(Decimal(value)*1000)
assert set(drops)==set(grid.NETS) and abs(1000*m["ir__drop__worst"]-max(drops.values()))<1e-8
print("IR mV", json.dumps(drops,allow_nan=False))
PY
