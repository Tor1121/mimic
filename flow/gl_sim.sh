#!/usr/bin/env bash
# Run the whole-chip pin-level tests (test/test.py) on the Yosys gate-level
# netlist from flow/gl_netlist.sh, using the IHP standard-cell models.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CELLS="${PDK_CELLS:?set PDK_CELLS to .../sg13cmos5l_stdcell/verilog}"
cd "$ROOT/test"
make SIM_BUILD=sim_build/ygl \
     VERILOG_SOURCES="$CELLS/sg13cmos5l_udp.v $CELLS/sg13cmos5l_stdcell.v $ROOT/flow/reports/chip_gl.v $ROOT/test/tb.v" \
     COMPILE_ARGS="-DFUNCTIONAL -DSIM" PROJECT_SOURCES= "$@"
