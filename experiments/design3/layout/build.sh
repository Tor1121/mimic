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
pdk=ihp-sg13cmos5l
pdk_ref=e73adb4045731ddec21634146d536380057f6a26
image=ghcr.io/librelane/librelane@sha256:95c84e53d1859d0c2a1a766038679845b0cfd215d317785880c909d949818e07
image_id=sha256:262e41929dc9146ea00a05c6131d33195e2e52416b29c0867fd1114bbc926190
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
cd chip
./tt/tt_tool.py --create-user-config --pdk "$pdk"
python3 - "$density" "$variant" <<'PY'
import json, os, sys
from pathlib import Path
p = Path("src/config_merged.json")
d = int(sys.argv[1])
s = p.read_text()
old = '"PL_TARGET_DENSITY_PCT": 40,'
if s.count(old) != 1 or not 35 <= d <= 65:
    raise ValueError("Unknown initial configuration or unsuitable density")
new = s.replace(old, f'"PL_TARGET_DENSITY_PCT": {d},')
assert json.loads(new) == dict(json.loads(s), PL_TARGET_DENSITY_PCT=d)
if sys.argv[2] == "two-dev4":
    # Reconstruct the original half-spacing pilot only on explicit request.
    mode = os.environ.get("DEV4_CLOCK", "none")
    config = json.loads(new)
    if {"CTS_APPLY_NDR", "GRT_OVERFLOW_ITERS", "CTS_SINK_CLUSTERING_SIZE"} & config.keys():
        raise ValueError("Unexpected upstream clock settings")
    if mode == "pilot" and d == 50 and os.environ.get("PREPARE_ONLY") == "1":
        pass
    elif mode == "none":
        # Automatic clustering overloaded 112 clock leaves before routing.
        new = json.dumps(dict(config, CTS_APPLY_NDR="none", CTS_SINK_CLUSTERING_SIZE=7), indent=2)
    elif mode == "half5":
        # Fallback only after a regression in extracted timing.
        new = json.dumps(dict(config, GRT_OVERFLOW_ITERS=5, CTS_SINK_CLUSTERING_SIZE=7), indent=2)
    else:
        raise ValueError("Invalid dev4 clock profile for this build")
p.write_text(new)
PY
cp src/config_merged.json ../evidence/
sha256sum src/*.v src/*.vh src/config*.json > ../evidence/source.sha256
mounts=()
case "$routing" in
    original) ;;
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
if [[ "${PREPARE_ONLY:-0}" == 1 ]]; then exit 0; fi
pdk_manifest=$lab/layout/pdk.sha256
case "$variant" in
    two-dev4) source "$lab/../two_crc/dev4/toolchain.sh" ;;
    two|two-rim) echo "Historical route. Build two-dev4 instead." >&2; exit 2 ;;
esac
if [[ -z "${PDK_ROOT:-}" ]]; then
    export PDK_ROOT="$(realpath ..)/pdks/$pdk_ref"
    mkdir -p "$PDK_ROOT"
    while read -r sha asset; do
        curl -fsSL --retry 3 "https://github.com/fossi-foundation/ciel-releases/releases/download/ihp-sg13-$pdk_ref/$asset" -o "../$asset"
        echo "$sha  ../$asset" | sha256sum -c -
        tar xf "../$asset" -C "$PDK_ROOT"
    done < "$pdk_manifest"
fi
test -s "$PDK_ROOT/$pdk/libs.tech/librelane/config.tcl"
if [[ $variant == two-dev4 ]]; then verify_dev4_pdk >../evidence/pdk.txt; fi
if ! docker image inspect "$image_id" >/dev/null 2>&1; then docker pull "$image"; fi
docker image inspect --format '{{.Id}}' "$image_id" | tee ../evidence/image.txt
test "$(cat ../evidence/image.txt)" = "$image_id"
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
