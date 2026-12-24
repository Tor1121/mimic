#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Full reproducible build from a staged tree. Requires tt-support-tools'
# Python dependencies, Docker and git. Use only a fresh work directory.
set -euo pipefail
lab="$(cd "$(dirname "$0")/.." && pwd)"
target="${1:?new work directory}"
tools="$(realpath "${2:?tt-support-tools checkout}")"
density="${3:?target density}"
variant="${4:-b1}"
routing="${5:-original}"
router="${6:-original}"
pdk=ihp-sg13cmos5l
source "$lab/layout/toolchain.sh"
test "$(git -C "$tools" rev-parse HEAD)" = a329b99ef7e38e8c7953c06e2a02fb94bf67dbdd
test -z "$(git -C "$tools" status --porcelain --untracked-files=no)"
mkdir "$target"
cd "$target"
mkdir evidence
python3 -B "$lab/stage.py" "$PWD/index" --variant "$variant" | tee evidence/stage.txt
tree=$(git -C index write-tree)
printf '%s\n' "$variant" >evidence/variant.txt
mkdir chip
git -C index archive "$tree" | tar -x -C chip
git -C "$tools" archive HEAD | (mkdir chip/tt && tar -x -C chip/tt)
cp "$lab/identity.json" evidence/
python3 -B "$lab/layout/dev4.py" adapt chip --evidence evidence
cd chip
./tt/tt_tool.py --create-user-config --pdk "$pdk"
python3 - "$density" <<'PY'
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
p.write_text(new)
PY
python3 -B "$lab/layout/grt_profile.py" set src/config_merged.json "$router"
cp src/config_merged.json ../evidence/
python3 -B "$lab/layout/dev4.py" config src/config_merged.json
sha256sum src/*.v src/*.vh src/config*.json > ../evidence/source.sha256
mounts=()
case "$routing" in
    original)
        python3 -B "$lab/layout/dev4.py" guides "$PWD" --evidence ../evidence
        ;;
    preserve)
        # The modified guide planner exists only in a read-only mount.
        # Do not change a byte of the original chip checkout.
        guide=$(realpath -m ../evidence/guide-overlay)
        dest=$PWD/verif/layout/obstacle.py
        python3 -B "$lab/layout/guides/stage.py" "$dest" "$guide"
        python3 -B "$lab/layout/guides/stage.py" "$dest" "$guide" --check
        mounts+=(--mount "type=bind,src=$guide/obstacle.py,dst=$dest,readonly")
        ;;
    *) echo "Unknown guide plan" >&2; exit 2 ;;
esac
if [[ "$router" == groups8 || "$router" == groups8-s7 || "$router" == groups8-s7-t32 || "$router" == groups8-s7-t32-p9 || "$router" == groups8-m1 || "$router" == groups8-m1-s[78] ]]; then
    test "$routing" = original
    python3 -B "$lab/layout/dev4.py" groups "$PWD" --evidence ../evidence
fi
if [[ "$variant" == e1 || "$variant" == c2 ]]; then
    python3 -B "$lab/layout/dev4.py" strength "$PWD" --evidence ../evidence
fi
if [[ "$router" == groups8-s7-t32-p9 ]]; then
    python3 -B "$lab/layout/probe_window.py" "$PWD" ../evidence
fi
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
    "${mounts[@]}" "$image_id" python3 -m librelane --manual-pdk --pdk-root "$PDK_ROOT" --pdk "$pdk" \
    --run-tag wokwi --force-run-dir runs/wokwi --hide-progress-bar -j 4 src/config_merged.json \
    > flow.log 2>&1 || rc=$?
date -u +%FT%TZ > ../evidence/end
echo "$rc" > ../evidence/exit.code
tail -n 30 flow.log
exit "$rc"
