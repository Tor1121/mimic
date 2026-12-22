#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Run any selected package tests against a staged chip, reusing one build.
set -eu
if [ "$#" -lt 1 ] || [ "$#" -gt 2 ]; then
    echo "usage: $0 CHIP_DIRECTORY [MODULE1,MODULE2,...]" >&2
    exit 2
fi
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
lab=$(dirname "$here")
repo=$(CDPATH= cd -- "$lab"/../.. && pwd)
chip=$(CDPATH= cd -- "$1" && pwd)
modules=${2:-report_pins,repeat_pins,timer_pins}
cd "$chip/test"
export PYTHONPATH="$here:$lab/overlap:$lab/link:$repo:$chip/sw/tests:${PYTHONPATH-}"
export PYTHONDONTWRITEBYTECODE=1
export COCOTB_RESULTS_FILE=${COCOTB_RESULTS_FILE:-report-results.xml}
exec make -j1 SIM=verilator SIM_BUILD=sim_build/veripkg \
    MACRO_ARGS="--timing -Wno-fatal --x-assign 0 --x-initial 0" \
    BUILD_ARGS="-j1 OPT_FAST=-O1" COCOTB_TEST_MODULES="$modules"
