#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Full reproducible build from a staged tree. Requires tt-support-tools'
# Python dependencies, Docker and git. Use only a fresh work directory.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
lab=$here/../design3
target="${1:?new work directory}"
tools="$(realpath "${2:?tt-support-tools checkout}")"
density="${3:?target density}"
spacing="${4:-none}"
variant=e2-dual

pdk=ihp-sg13cmos5l
source "$lab/layout/toolchain.sh"
test "$(git -C "$tools" rev-parse HEAD)" = a329b99ef7e38e8c7953c06e2a02fb94bf67dbdd
test -z "$(git -C "$tools" status --porcelain --untracked-files=no)"
mkdir "$target"
cd "$target"
mkdir evidence
python3 -B "$here/stage.py" "$PWD/index" --layout | tee evidence/stage.txt
tree=$(git -C index write-tree)
printf '%s\n' "$variant" >evidence/variant.txt
mkdir chip
git -C index archive "$tree" | tar -x -C chip
git -C "$tools" archive HEAD | (mkdir chip/tt && tar -x -C chip/tt)
cp "$here/identity.json" "$here/guide_api.json" "$here/sta_api.json" "$here/leaf.json" "$here/dev4.json" evidence/
python3 -B "$lab/layout/dev4.py" adapt chip --evidence evidence
cd chip
./tt/tt_tool.py --create-user-config --pdk "$pdk"
python3 - "$density" "$spacing" <<'PY'
import json, sys
from pathlib import Path
p = Path("src/config_merged.json")
d = int(sys.argv[1])
s = p.read_text()
old = '"PL_TARGET_DENSITY_PCT": 40,'
if s.count(old) != 1 or not 35 <= d <= 65:
    raise ValueError("Unknown initial configuration or unsuitable density")
new = s.replace(old, f'"PL_TARGET_DENSITY_PCT": {d},')
assert json.loads(new) == dict(json.loads(s), PL_TARGET_DENSITY_PCT=d)
base = json.loads(new)
if set(base) & {"CTS_APPLY_NDR", "GRT_OVERFLOW_ITERS", "RT_MIN_LAYER", "RT_CLOCK_MIN_LAYER"}:
    raise ValueError("Expected the pinned dev4 defaults before the clock rule")
Path("../evidence/before-clock.json").write_text(new)
change = {"none": {"CTS_APPLY_NDR": "none"}, "half5": {"GRT_OVERFLOW_ITERS": 5},
          "signal-m1": {"CTS_APPLY_NDR": "none", "RT_MIN_LAYER": "Metal1",
                        "RT_CLOCK_MIN_LAYER": "Metal2"}}[sys.argv[2]]
if sys.argv[2] == "signal-m1":
    Path("../evidence/signal-m1.json").write_text(json.dumps(change, indent=2) + "\n")
marker = f'"PL_TARGET_DENSITY_PCT": {d},'
updated = new.replace(marker, marker + "".join(f'\n    "{k}": {json.dumps(v)},' for k, v in change.items()))
if json.loads(updated) != dict(base, **change):
    raise ValueError("Unexpected configuration change")
p.write_text(updated)
PY
cp src/config_merged.json ../evidence/
python3 -B "$lab/layout/dev4.py" config src/config_merged.json
sha256sum src/*.v src/*.vh src/config*.json > ../evidence/source.sha256
if [[ "${PREPARE_ONLY:-0}" == 1 ]]; then exit 0; fi
if [[ -z "${PDK_ROOT:-}" ]]; then
    export PDK_ROOT="$(realpath ..)/pdks/$pdk_ref"
    mkdir -p "$(dirname "$PDK_ROOT")"
    bash "$lab/layout/install_pdk.sh" "$PDK_ROOT"
fi
test -s "$PDK_ROOT/$pdk/libs.tech/librelane/config.tcl"
check_dev4 ../evidence
mkdir -p runs/wokwi
date -u +%FT%TZ > ../evidence/start
rc=0
docker run --rm --network none -v "$PDK_ROOT:$PDK_ROOT:ro" -v "$PWD:$PWD" -w "$PWD" \
    "$image_id" python3 -m librelane --manual-pdk --pdk-root "$PDK_ROOT" --pdk "$pdk" \
    --run-tag wokwi --force-run-dir runs/wokwi --hide-progress-bar -j 4 src/config_merged.json \
    > flow.log 2>&1 || rc=$?
date -u +%FT%TZ > ../evidence/end
echo "$rc" > ../evidence/exit.code
tail -n 30 flow.log
exit "$rc"
