#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
chip=$(realpath "$1")
work=$(realpath -m "$2")
here=$(dirname "$(realpath "$0")")
mkdir "$work"
cd "$work"
src="$chip/src"
runtime=$(yosys-config --datdir)/include/backends/cxxrtl/runtime
test -f "$runtime/cxxrtl/cxxrtl.h"
cat >port.ys <<EOF
read_verilog -I$src $src/mimic_spi.v
hierarchy -check -top mimic_spi
proc
flatten
opt -full
check -assert
write_cxxrtl -g0 -O6 port-rtl.cc
EOF
yosys -Q -T port.ys >port.log
"${WASI_CXX:-clang++-19}" --target=wasm32-wasi --sysroot="${WASI_SYSROOT:-/usr}" \
    -mexec-model=reactor -O2 -std=c++17 -DNDEBUG -fno-exceptions -fno-rtti \
    -I"$runtime" -Wl,--strip-all -Wl,--export=reset_port,--export=receive \
    -I. "$here/reference.cc" -o port.wasm
