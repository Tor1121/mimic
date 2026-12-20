#!/usr/bin/env bash
# Use an empty working directory for each run. The first argument is
# the staged two-feature chip and the second is the PDK's libs.ref.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(realpath "$1")
ref=$(realpath "$2")
mode=$3
test ! -e ports.log && test ! -e results.xml || exit 1
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$here:$here/../combined:$root/test:$root/sw:$root/sw/tests:${PYTHONPATH:-}"
cells=$ref/sg13cmos5l_stdcell/verilog
ram=$ref/sg13cmos5l_sram/verilog
memory=("$ram/RM_IHPSG13_1P_core_behavioral_bm_bist.v" "$ram/RM_IHPSG13_1P_1024x16_c2_bm_bist.v")
options=()
case "$mode" in
    rtl)
        read -r -a modules < <(sed -n 's/^PROJECT_SOURCES = //p' "$root/test/Makefile")
        test "${#modules[@]}" -eq 10
        sources=("${modules[@]/#/$root\/src\/}" "${memory[@]}")
        flags="-DMIMIC_SRAM_MACRO -I$root/src"
        ;;
    fast|slow)
        final=$(realpath "$4")
        delay=min
        if [ "$mode" = slow ]; then delay=max; fi
        python3 "$root/flow/sdf/prepare.py" "$final"/nl/*.nl.v "$final"/sdf/nom_"$mode"_*/*.sdf "$mode"
        iverilog-vpi "$root/flow/sdf/audit.c"
        sources=("$cells/sg13cmos5l_udp.v" "$cells/sg13cmos5l_stdcell.v" "${memory[@]}" dut.v)
        flags="-DDELAYS -gspecify -ginterconnect -T$delay"
        options+=("SIM_ARGS=-M. -maudit" "COCOTB_PLUSARGS=-sdf-verbose")
        ;;
    *) exit 2 ;;
esac
sources+=("$root/test/tb.v" "$here/monitor.v")
make -f "$(cocotb-config --makefiles)/Makefile.sim" SIM=icarus TOPLEVEL_LANG=verilog \
    COCOTB_TOPLEVEL=tb COCOTB_TEST_MODULES=timed_pins WAVES=0 \
    VERILOG_SOURCES="${sources[*]}" COMPILE_ARGS="-s monitor $flags" "${options[@]}" >run.log 2>&1 || {
        tail -22 run.log
        exit 1
    }
python3 -m cocotb_tools.check_results results.xml
grep 'TESTS=' run.log | tail -1
