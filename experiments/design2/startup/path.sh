#!/usr/bin/env bash
# Run the original host and peer unchanged, with a passive probe beside the chip.
set -euo pipefail
lab=$(cd "$(dirname "$0")/.." && pwd)
candidate=$(realpath "$1")
ram="$PDK_ROOT/ihp-sg13cmos5l/libs.ref/sg13cmos5l_sram/verilog"
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$lab/delays:$lab/combined:$candidate/test:$candidate/sw:$candidate/sw/tests"
read -r -a files < <(sed -n 's/^PROJECT_SOURCES = //p' "$candidate/test/Makefile")
sources=("${files[@]/#/$candidate\/src\/}" "$ram"/RM_IHPSG13_1P_{core_behavioral,1024x16_c2}_bm_bist.v
         "$candidate/test/tb.v" "$lab/delays/monitor.v" "$lab/startup/path.sv")
test ! -e ports.log && test ! -e results.xml || exit 1
make -f "$(cocotb-config --makefiles)/Makefile.sim" SIM=icarus TOPLEVEL_LANG=verilog \
     COCOTB_TOPLEVEL=tb COCOTB_TEST_MODULES=timed_pins WAVES=0 \
     VERILOG_SOURCES="${sources[*]}" \
     COMPILE_ARGS="-s monitor -s store_path -DMIMIC_SRAM_MACRO -I$candidate/src" | tee path.log
python3 -m cocotb_tools.check_results results.xml
grep '^WITNESS' path.log
python3 -B "$lab/startup/decode.py" ports.log
