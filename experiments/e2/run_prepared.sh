#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Variant of build.sh for a PREPARE_ONLY directory and an already-started
# offline container. Never open another writable copy of the tool image.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
layout=$here/../design3/layout
source "$layout/toolchain.sh"
work=$(realpath "${1:?newly prepared trial}")
worker=${2:?container}
pdk=ihp-sg13cmos5l
meta=$work/evidence
cd "$work/chip"
test ! -e runs/wokwi
test ! -e "$meta/start"
test "$(docker inspect --format '{{.Image}}' "$worker")" = "$image_id"
test "$(docker inspect --format '{{.HostConfig.NetworkMode}}' "$worker")" = none
docker inspect --format '{{json .Mounts}}' "$worker" | python3 -c '
import json, sys
mounts = {m["Destination"]:m for m in json.load(sys.stdin)}
for path, rw in zip(sys.argv[1:], [True, False]):
    m = mounts[path]
    if m["Source"] != path or m["Type"] != "bind" or m["RW"] != rw:
        sys.exit("Wrong mount for " + path)
' "$PWD" "${PDK_ROOT:?}"
test -s "$PDK_ROOT/$pdk/libs.tech/librelane/config.tcl"
python3 -B "$here/physical.py" "$work" source
python3 -B "$layout/dev4.py" config src/config_merged.json
flow=(src/config_merged.json)
if [[ -f "$meta/selection.json" ]]; then
    flow=(reserve.json --from Project.RestoreObstructions --with-initial-state "$PWD/initial.json")
fi
docker image inspect --format '{{.Id}}' "$image_id" | tee "$meta/image.txt"
test "$(cat "$meta/image.txt")" = "$image_id"
docker exec "$worker" python3 -c '
from importlib.resources import files
from librelane import __version__
import yaml
pdk = yaml.safe_load(files("librelane").joinpath("pdk_hashes.yaml").read_text())["ihp-sg13"]
print(__version__, pdk)
' > "$meta/selection.txt"
test "$(cat "$meta/selection.txt")" = "3.1.0.dev4 $pdk_ref"
python3 -B "$layout/dev4.py" kit "$PDK_ROOT" > "$meta/kit.json"
df -h .
free -h
mkdir -p runs/wokwi
date -u +%FT%TZ > "$meta/start"
rc=0
docker exec -w "$PWD" "$worker" python3 -m librelane --manual-pdk \
    --pdk-root "$PDK_ROOT" --pdk "$pdk" --run-tag wokwi --force-run-dir runs/wokwi \
    --hide-progress-bar -j 4 "${flow[@]}" > flow.log 2>&1 || rc=$?
date -u +%FT%TZ > "$meta/end"
echo "$rc" > "$meta/exit.code"
tail -n 30 flow.log
if [[ $rc == 0 && -f "$meta/selection.json" ]]; then
    python3 -B "$here/../design2/reserve/verify.py" "$PWD" "$PWD/runs/wokwi" | tee "$meta/compare.json"
fi
exit "$rc"
