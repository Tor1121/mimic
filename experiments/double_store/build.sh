#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Start a fresh dev4 build. Run the capture comparison before starting.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
chip=$(realpath -m "${1:?new build directory}")
tools=$(realpath "${2:?support tools checkout}")
pdk=$(realpath "${PDK_ROOT:?process kit root}")
density=${3:-40}
[[ $density =~ ^[0-9]+$ ]]
test "$(git -C "$tools" rev-parse HEAD)" = a329b99ef7e38e8c7953c06e2a02fb94bf67dbdd
test -f "$pdk/ihp-sg13cmos5l/libs.tech/librelane/config.tcl"
source "$here/dev4.sh"
mkdir "$chip"
bash "$here/stage.sh" "$chip-index"
git -C "$chip-index" archive "$(git -C "$chip-index" write-tree)" | tar xf - -C "$chip"
cd "$chip"
mkdir tt
git -C "$tools" archive HEAD | tar xf - -C tt
./tt/tt_tool.py --create-user-config --pdk ihp-sg13cmos5l
python3 - "$density" <<'PY'
import json
from pathlib import Path
import sys
p = Path("src/config_merged.json")
s = p.read_text()
old = '"PL_TARGET_DENSITY_PCT": 40,'
if s.count(old) != 1 or json.loads(s)["CLOCK_PERIOD"] != 20.833333:
    raise ValueError("Check base configuration")
p.write_text(s.replace(old, f'"PL_TARGET_DENSITY_PCT": {int(sys.argv[1])},'))
PY
mkdir -p runs/wokwi
cp "$here/retain_probe.py" .
mkdir audit
cp "$here/dev4.py" "$here/grid.py" audit/
python3 -B "$here/dev4.py" config
docker run --name "$(basename "$chip")" --detach --network none "${image_args[@]}" \
    -v "$pdk:$pdk:ro" -v "$chip:$chip" -w "$chip" "$image" sh -c '
    python3 -B retain_probe.py >retain.log 2>&1 &
    python3 -m librelane --manual-pdk --pdk-root "$1" --pdk ihp-sg13cmos5l \
        --run-tag wokwi --force-run-dir runs/wokwi --hide-progress-bar -j 4 \
        src/config_merged.json >flow.log 2>&1
    rc=$?
    echo "$rc" >flow.exit.code
    if [ "$rc" = 0 ] || [ -s runs/wokwi/final/metrics.json ]; then
        PDK_ROOT="$1" python3 -B audit/dev4.py overlaps >overlaps.log 2>&1
        gate=$?
        echo "$gate" >overlaps.exit.code
        if [ "$rc" = 0 ]; then rc=$gate; fi
    fi
    echo "$rc" >exit.code
    exit "$rc"' sh "$pdk"
