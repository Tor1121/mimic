#!/usr/bin/env bash
set -eu
here=$(cd "$(dirname "$0")" && pwd)
root=$(realpath "$1")
ref=$(realpath "$2")
mode=$3
cells=$ref/sg13cmos5l_stdcell/verilog
ram=$ref/sg13cmos5l_sram/verilog
memory=("$ram/RM_IHPSG13_1P_core_behavioral_bm_bist.v" "$ram/RM_IHPSG13_1P_1024x16_c2_bm_bist.v")
options=()
extras=()
args=()
case "$mode" in
    rtl)
        read -r -a modules < <(sed -n 's/^PROJECT_SOURCES = //p' "$root/test/Makefile")
        test "${#modules[@]}" -eq 10
        sources=("${modules[@]/#/$root\/src\/}" "${memory[@]}")
        flags=(-DMIMIC_SRAM_MACRO "-I$root/src")
        ;;
    fast|slow)
        final=$(realpath "$4")
        delay=min
        if [ "$mode" = slow ]; then delay=max; fi
        python3 "$root/flow/sdf/prepare.py" "$final"/nl/*.nl.v "$final"/sdf/nom_"$mode"_*/*.sdf "$mode"
        iverilog-vpi "$root/flow/sdf/audit.c"
        sources=("$cells/sg13cmos5l_udp.v" "$cells/sg13cmos5l_stdcell.v" "${memory[@]}" dut.v)
        flags=(-DDELAYS -gspecify -ginterconnect "-T$delay")
        options+=(-M. -maudit)
        args+=(-sdf-verbose)
        ;;
    *) exit 2 ;;
esac
iverilog -g2012 -s tb -s drive "${flags[@]}" -o simulate "${sources[@]}" "$root/test/tb.v" "$here/drive.v"
vvp "${options[@]}" simulate -none "${args[@]}" >run.log 2>&1 || { tail -7 run.log; exit 1; }
tail -3 run.log
