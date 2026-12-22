#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Only a copy of the actual input and the planner are visible to the inspector.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
work=$(realpath "${1:?selected guide experiment}")
reports=$work/evidence
guide=$reports/guide-overlay
test -s "$work/capture/before.odb"
id=sha256:262e41929dc9146ea00a05c6131d33195e2e52416b29c0867fd1114bbc926190
expected=$(python3 -B -c 'import sys,json;print(json.load(open(sys.argv[1]))["state_in"]["odb"])' "$reports/repair.json")
python3 -B "$here/guides/stage.py" "$work/chip/verif/layout/obstacle.py" "$guide" --check
mkdir "$reports/inspection"
docker run --rm --network none -v "$work/capture:/input:ro" -v "$guide:/plan:ro" \
    -v "$reports/inspection:/out" -w /out "$id" \
    openroad -exit -no_splash -threads 1 -python /plan/obstacle.py \
        --inspect-only /input/before.odb "$expected" /out/audit.json >"$reports/inspection/log.txt" 2>&1 \
        || { tail -30 "$reports/inspection/log.txt";exit 1; }
python3 -B "$here/guides/verify.py" "$work/chip/verif/layout/obstacle.py" "$guide" \
    "$reports"/*-project-repairrouting/guides/guide-audit.json "$reports/repair.json" \
    --capture "$work/capture/before.odb" --inspection "$reports/inspection/audit.json" \
    |tee "$reports/inspection/verified.json"
