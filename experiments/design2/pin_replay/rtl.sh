#!/usr/bin/env bash
set -eu
here=$(cd "$(dirname "$0")" && pwd)
root=$(realpath "$1")
ref=$(realpath "$2")
ram=$ref/sg13cmos5l_sram/verilog
memory=("$ram/RM_IHPSG13_1P_core_behavioral_bm_bist.v" "$ram/RM_IHPSG13_1P_1024x16_c2_bm_bist.v")
read -r -a modules < <(sed -n 's/^PROJECT_SOURCES = //p' "$root/test/Makefile")
test "${#modules[@]}" -eq 10
printf 'module pin_check; tb tb(); drive drive(); endmodule\n' > pin_check.v
verilator --binary --timing --top-module pin_check -j 1 -Wno-fatal -DMIMIC_SRAM_MACRO \
    "-I$root/src" "${modules[@]/#/$root\/src\/}" "${memory[@]}" \
    "$root/test/tb.v" "$here/drive.v" pin_check.v >compile.log 2>&1 || {
    grep -m 10 '%Error' compile.log || tail -5 compile.log
    exit 1
}
./obj_dir/Vpin_check > run.log 2>&1 || { tail -7 run.log; exit 1; }
tail -6 run.log
