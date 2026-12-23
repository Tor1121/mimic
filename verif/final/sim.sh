#!/usr/bin/env bash
# Run in a new directory. REF and NL identify the PDK libs.ref and submission.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
root=$(realpath "$here/../..")
sdf=$root/flow/sdf
export PYTHONPATH="$here:$root/test:$root/sw"
cells=$REF/sg13cmos5l_stdcell/verilog
ram=$REF/sg13cmos5l_sram/verilog
sources=("$cells/sg13cmos5l_udp.v" "$cells/sg13cmos5l_stdcell.v"
         "$ram/RM_IHPSG13_1P_core_behavioral_bm_bist.v"
         "$ram/RM_IHPSG13_1P_1024x16_c2_bm_bist.v")
case "$1" in
    fast) delay=min ;;
    slow) delay=max ;;
    typ) delay=typ ;;
    *) exit 2 ;;
esac
case "${2:-timed}" in
    timed) module=timed ;;
    io_phase) module=io_phase ;;
    rx_capture) module=rx_capture ;;
    rx_direct) module=rx_direct ;;
    *) exit 2 ;;
esac
python3 "$sdf/prepare.py" "$NL" raw.sdf "$1"
iverilog-vpi "$sdf/audit.c"
sources+=(dut.v "$root/test/tb.v" "$here/annotate.v")
make -f "$(cocotb-config --makefiles)/Makefile.sim" SIM=icarus TOPLEVEL_LANG=verilog \
    COCOTB_TOPLEVEL=tb COCOTB_TEST_MODULES="$module" WAVES=0 \
    VERILOG_SOURCES="${sources[*]}" COMPILE_ARGS="-s annotate -gspecify -ginterconnect -T$delay" \
    SIM_ARGS="-M. -maudit" COCOTB_PLUSARGS="-sdf-verbose" >run.log 2>&1
