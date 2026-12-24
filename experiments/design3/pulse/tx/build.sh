#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Link the pulse transmitter probe to the existing frozen package. No Verilog edits.
set -euo pipefail
pair=$(realpath "${1:?build directory from boot/pins/build.sh}")
here=$(dirname "$(realpath "$0")")
out=$(realpath -m "${2:?new directory}")
root=$(sed -n 's/^VERILATOR_ROOT = //p' "$pair/Vpackage.mk")
test -f "$root/include/verilated.h"
sha256sum -c "$pair/sources.sha256"
mkdir "$out"
sha256sum "$here/package.cpp" "$pair"/{Vpackage__ALL.a,verilated.o,verilated_threads.o} >"$out/input.sha256"
c++ -std=c++17 -O2 -pthread -I"$root/include" -I"$root/include/vltstd" -I"$pair" \
    "$here/package.cpp" "$pair/Vpackage__ALL.a" "$pair/verilated.o" "$pair/verilated_threads.o" \
    -o "$out/Vpackage"
sha256sum -c "$out/input.sha256"
sha256sum "$out/Vpackage" >"$out/package.sha256"
