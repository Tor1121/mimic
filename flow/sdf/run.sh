#!/usr/bin/env bash
# From a fresh directory per corner. Supply the LibreLane final directory
# and the same PDK's libs.ref. Requires Icarus with -ginterconnect and cocotb.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
final=$(realpath "$1")
ref=$(realpath "$2")
case "$3" in
    slow) delay=max ;;
    fast) delay=min ;;
    *) exit 2 ;;
esac
cells=$ref/sg13cmos5l_stdcell/verilog
ram=$ref/sg13cmos5l_sram/verilog
python3 "$here/prepare.py" "$final"/nl/*.nl.v "$final"/sdf/nom_"$3"_*/*.sdf "$3"
iverilog-vpi "$here/audit.c"
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$here:$root/test:$root/sw:${PYTHONPATH:-}"
sources=("$cells/sg13cmos5l_udp.v" "$cells/sg13cmos5l_stdcell.v"
         "$ram/RM_IHPSG13_1P_core_behavioral_bm_bist.v"
         "$ram/RM_IHPSG13_1P_1024x16_c2_bm_bist.v"
         dut.v "$root/test/tb.v" "$here/observe.v")
time make -f "$(cocotb-config --makefiles)/Makefile.sim" SIM=icarus TOPLEVEL_LANG=verilog \
    COCOTB_TOPLEVEL=tb COCOTB_TEST_MODULES=trial WAVES=0 \
    VERILOG_SOURCES="${sources[*]}" COMPILE_ARGS="-s observe -gspecify -ginterconnect -T$delay" \
    SIM_ARGS="-M. -maudit" COCOTB_PLUSARGS="-sdf-verbose" >run.log 2>&1
python3 "$here/check.py" "$3"
