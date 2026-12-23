#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Resume only the recorded step 47 failure. Preserve all original reports.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
old=/workspace/ds-dev4-first
work=/workspace/ds-dev4-resume
source "$here/dev4.sh"
cd "$old"
test "$(cat exit.code)" = 1
test "$(docker inspect --format '{{.State.Status}}' ds-dev4-first)" = exited
test "$(git -C "$old-index" write-tree)" = ab638ffdec9e2982a97d9d61d14f62f0d03702e5
record=$here/results/dev4-step47-failure.txt
grep -E '^[0-9a-f]{64}  ' "$record" | sha256sum -c -
echo 'a4a28d3dd51c5ae63e6cfaffbd3190d5fe611968d49d19382ee1308941605044  src/config_merged.json' | sha256sum -c -
state=$(realpath runs/wokwi/46-*/state_out.json)
python3 -B - "$state" "$record" <<'PY'
from hashlib import sha256
import json
from pathlib import Path
import sys
state, evidence = map(Path, sys.argv[1:])
lines = evidence.read_text().splitlines()
for name, field in json.loads(state.read_bytes()).items():
    if name == "metrics" or not field:
        continue
    for corner, item in (field.items() if isinstance(field, dict) else [("", field)]):
        digest = sha256(Path(item).read_bytes()).hexdigest()
        if f"{name} {corner} {digest}" not in lines:
            raise ValueError(item)
PY
mkdir "$work"
git -C "$old-index" archive ab638ffdec9e2982a97d9d61d14f62f0d03702e5 | tar xf - -C "$work"
git -C "$work" apply --whitespace=error "$here/corner.patch"
cp src/config_merged.json "$work/src/"
cp -r tt "$work/"
cp "$here/retain_probe.py" "$work/"
cp /workspace/ds-dev-api/verif/layout/obstacle.py "$work/verif/layout/"
echo "1869879f0bba65d0df6b0bdac52612228eaf8cb3cd6ab8421588b54d6adfbece  $work/verif/layout/obstacle.py" | sha256sum -c -
mkdir -p "$work/runs/wokwi"
for n in {01..46}; do
    step=("$old/runs/wokwi/$n"-*)
    test -s "${step[0]}/state_out.json"
    ln -s "${step[0]}" "$work/runs/wokwi/"
done
docker run --network none --name ds-dev4-resume --detach "${image_args[@]}" \
    -v "$pdk:$pdk:ro" -v "$old:$old:ro" -v "$work:$work" -w "$old" \
    -v "$work/verif/layout/obstacle.py:$old/verif/layout/obstacle.py:ro" \
    -v "$work/src/librelane_plugin_mimic_repair.py:$old/src/librelane_plugin_mimic_repair.py:ro" \
    -v "$work/verif/layout/corner.tcl:$old/verif/layout/corner.tcl:ro" \
    "$image" sh -c '
    (cd "$2" && python3 -B retain_probe.py >retain.log 2>&1) &
    python3 -B -m librelane --manual-pdk --pdk-root "$1" --pdk ihp-sg13cmos5l \
        --run-tag wokwi --force-run-dir "$2/runs/wokwi" --hide-progress-bar -j 4 \
        src/config_merged.json --from Project.RepairRouting --with-initial-state "$3" \
        >"$2/flow.log" 2>&1
    rc=$?
    echo "$rc" >"$2/exit.code"
    exit "$rc"' sh "$pdk" "$work" "$state"
