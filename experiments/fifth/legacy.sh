#!/usr/bin/env bash
# Run main's tests and Python reference against only the candidate RTL.
set -euo pipefail
control=$(realpath "$1")
chip=$(realpath "$2")
cd "$control/verif/lockstep"
make SRC="$chip/src" SIM_BUILD="$chip/legacy" SEEDS=20 CYCLES=4000 \
    COCOTB_RESULTS_FILE="$chip/legacy.xml" >"$chip/legacy.log" 2>&1
