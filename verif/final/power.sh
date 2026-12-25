#!/usr/bin/env bash
set -euo pipefail
here=$(realpath "$(dirname "$0")")
root=$(realpath "$here/../..")
export PYTHONPATH="$here:$root/test:$root/sw"
cells=$REF/sg13cmos5l_stdcell/verilog
ram=$REF/sg13cmos5l_sram/verilog
sources=("$cells/sg13cmos5l_udp.v" "$cells/sg13cmos5l_stdcell.v"
         "$ram/RM_IHPSG13_1P_core_behavioral_bm_bist.v"
         "$ram/RM_IHPSG13_1P_1024x32_c2_bm_bist.v" "$NL" "$here/activity.v")
export CORNER=typ
for ACTIVITY in idle uart usb; do
    export ACTIVITY
    mkdir "$ACTIVITY"
    (
        cd "$ACTIVITY"
        make -f "$(cocotb-config --makefiles)/Makefile.sim" SIM=icarus TOPLEVEL_LANG=verilog \
            COCOTB_TOPLEVEL=tb COCOTB_TEST_MODULES=activity SIM_BUILD=../compiled \
            VERILOG_SOURCES="${sources[*]}" COMPILE_ARGS="-DFUNCTIONAL -DSIM" \
            COCOTB_PLUSARGS="+$ACTIVITY" >simulation.log 2>&1
        sta -no_init -exit "$here/sta.tcl" >power.log 2>&1
    )
done
