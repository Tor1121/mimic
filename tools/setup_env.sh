#!/usr/bin/env bash
# Set up everything needed to build and verify Mimic on a fresh Linux machine:
#   - OSS CAD Suite (Yosys, Icarus Verilog, Verilator, SymbiYosys, cocotb)
#   - the IHP SG13CMOS5L standard-cell library (liberty + Verilog models)
#   - the official pioasm and the pico-examples .pio files (reference for tests)
#   - PIO programs by other people (tools/fetch_third_party.sh)
#
#   tools/setup_env.sh [dir]      # default dir: ~/mimic-tools  (about 2.5 GB, and 0.7 GB more while it unpacks)
#
# Needs: Linux on x86-64, git, curl, tar, make, cmake and a C++ compiler
# (the last two build pioasm). The Python packages are in sw/ and test/.
#   source [dir]/env.sh           # then: make -C verif/lockstep, etc.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"      # this script's directory, before we leave it
DIR="${1:-$HOME/mimic-tools}"
SUITE_DATE=2026-06-01
mkdir -p "$DIR" && cd "$DIR"

if [ ! -x oss-cad-suite/bin/yosys ]; then
  tag=${SUITE_DATE//-/}
  curl -L -o suite.tgz "https://github.com/YosysHQ/oss-cad-suite-build/releases/download/$SUITE_DATE/oss-cad-suite-linux-x64-$tag.tgz"
  tar xzf suite.tgz && rm suite.tgz
fi

# The process's cell library, at the version the Tiny Tapeout flow builds
# with (the same revision the verify workflow fetches its cell models from).
PDK_REV=89d42ee6d2fd9b50b86a1aada6fee6673c3e6008
PDK_PATHS=(
    "/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lib/"
    "/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog/"
    "/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lef/"
    "/ihp-sg13cmos5l/libs.tech/librelane/sg13cmos5l_stdcell/"   # latch_map.v, for make gl and make synth
)
# Each download goes to a directory of its own name with .part behind it and
# gets its name when it is complete, so a download that broke off half way
# (no network, a missing tool) is simply made again by the next run.
if [ ! -f pdk/ihp-sg13cmos5l/libs.tech/librelane/sg13cmos5l_stdcell/latch_map.v ] \
   || [ "$(git -C pdk rev-parse HEAD 2>/dev/null)" != "$PDK_REV" ]; then
  rm -rf pdk.part pdk
  git init -q pdk.part
  git -C pdk.part remote add origin https://github.com/IHP-GmbH/IHP-Open-PDK
  git -C pdk.part sparse-checkout init --no-cone
  git -C pdk.part sparse-checkout set "${PDK_PATHS[@]}"
  git -C pdk.part fetch -q --depth 1 --filter=blob:none origin "$PDK_REV"
  git -C pdk.part checkout -q FETCH_HEAD
  mv pdk.part pdk
fi

if [ ! -x pico-sdk/tools/pioasm/build/pioasm ]; then
  command -v cmake >/dev/null || { echo "cmake is needed to build pioasm (on Debian or Ubuntu: sudo apt install cmake g++)" >&2; exit 1; }
  rm -rf pico-sdk.part pico-sdk
  git clone --depth 1 --branch 2.3.1 --filter=blob:none --sparse https://github.com/raspberrypi/pico-sdk pico-sdk.part
  git -C pico-sdk.part sparse-checkout set tools/pioasm
  mv pico-sdk.part pico-sdk
  cmake -S pico-sdk/tools/pioasm -B pico-sdk/tools/pioasm/build -DPIOASM_VERSION_STRING=ref
  make -C pico-sdk/tools/pioasm/build -j"$(nproc)"
fi
if [ ! -d pico-examples/pio ]; then
  rm -rf pico-examples.part pico-examples
  git clone --depth 1 --branch sdk-2.3.1 --filter=blob:none --sparse https://github.com/raspberrypi/pico-examples pico-examples.part
  git -C pico-examples.part sparse-checkout set pio
  mv pico-examples.part pico-examples
fi
# PIO programs by other people, at pinned commits (the 22 beside Raspberry
# Pi's own 34)
if [ ! -d third-party ]; then
  rm -rf third-party.part
  "$HERE/fetch_third_party.sh" "$DIR/third-party.part" >/dev/null
  mv third-party.part third-party
fi

cat > env.sh <<ENV
# source this file
source "$DIR/oss-cad-suite/environment"
export PDK_LIB="$DIR/pdk/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib"
export PDK_CELLS="$DIR/pdk/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog"
export PIOASM="$DIR/pico-sdk/tools/pioasm/build/pioasm"
export PIO_EXAMPLES="$DIR/pico-examples/pio"
export PIO_THIRD_PARTY="$DIR/third-party"
ENV
echo "done. Now:  source $DIR/env.sh"
