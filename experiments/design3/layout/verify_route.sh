#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Each subtest rechecks the view digests before using anything from the route.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
suite=${1:?check suite}
mkdir results
cp "$here/post-suites.json" results/
python3 -B - "$suite" <<'PYTHON'
import json, sys
from pathlib import Path
plan = Path("results/post-suites.json")
items = json.loads(plan.read_bytes())
if sys.argv[1] not in items:
    raise SystemExit("Check absent from the run plan")
PYTHON
case "$suite" in
    physical)
        # A new measurement starts with an empty metric dictionary.
        bash "$here/grid.sh" trial
        cp trial/evidence/grid.{json,log} results/
        bash "$here/post.sh" trial physical results/physical
        ;;
    timed-slow|timed-fast)
        bash "$here/timing.sh" trial "${PREFIX:?download prefix}" "${suite#timed-}" "results/$suite"
        ;;
    logic|precheck|gate|pair|links|return|additional|overlay|inherited)
        bash "$here/post.sh" trial "$suite" "results/$suite"
        ;;
    *) echo "Unknown post-route suite: $suite" >&2;exit 2 ;;
esac
