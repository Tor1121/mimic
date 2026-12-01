#!/usr/bin/env bash
# Set up everything needed to build and verify Mimic on a fresh Linux machine:
#   - OSS CAD Suite (Yosys, Icarus Verilog, Verilator, SymbiYosys, cocotb)
#   - the IHP SG13CMOS5L standard-cell library (liberty + Verilog models)
#   - the official pioasm and the pico-examples .pio files (reference for tests)
#
#   tools/setup_env.sh [dir]      # default dir: ~/mimic-tools  (about 2.5 GB)
#   source [dir]/env.sh           # then: make -C verif/lockstep, etc.
set -euo pipefail
DIR="${1:-$HOME/mimic-tools}"
SUITE_DATE=2026-06-01
mkdir -p "$DIR" && cd "$DIR"

if [ ! -x oss-cad-suite/bin/yosys ]; then
  tag=${SUITE_DATE//-/}
  curl -L -o suite.tgz "https://github.com/YosysHQ/oss-cad-suite-build/releases/download/$SUITE_DATE/oss-cad-suite-linux-x64-$tag.tgz"
  tar xzf suite.tgz && rm suite.tgz
fi

if [ ! -d pdk/ihp-sg13cmos5l ]; then
  git clone --filter=blob:none --no-checkout --depth 1 https://github.com/IHP-GmbH/IHP-Open-PDK pdk
  git -C pdk sparse-checkout init --no-cone
  git -C pdk sparse-checkout set \
      "/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lib/" \
      "/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog/" \
      "/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lef/"
  git -C pdk checkout main
fi

if [ ! -x pico-sdk/tools/pioasm/build/pioasm ]; then
  git clone --depth 1 --branch 2.3.1 --filter=blob:none --sparse https://github.com/raspberrypi/pico-sdk
  git -C pico-sdk sparse-checkout set tools/pioasm
  cmake -S pico-sdk/tools/pioasm -B pico-sdk/tools/pioasm/build -DPIOASM_VERSION_STRING=ref
  make -C pico-sdk/tools/pioasm/build -j"$(nproc)"
fi
if [ ! -d pico-examples/pio ]; then
  git clone --depth 1 --branch sdk-2.3.1 --filter=blob:none --sparse https://github.com/raspberrypi/pico-examples
  git -C pico-examples sparse-checkout set pio
fi

cat > env.sh <<ENV
# source this file
source "$DIR/oss-cad-suite/environment"
export PDK_LIB="$DIR/pdk/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib"
export PDK_CELLS="$DIR/pdk/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog"
export PIOASM="$DIR/pico-sdk/tools/pioasm/build/pioasm"
export PIO_EXAMPLES="$DIR/pico-examples/pio"
ENV
echo "done. Now:  source $DIR/env.sh"
