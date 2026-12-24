#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Link one driver to a read-only copy of the frozen package library.
set -euo pipefail
pair=$(realpath "${1:?build directory from boot/pins/build.sh}")
here=$(dirname "$(realpath "$0")")
out=$(realpath -m "${2:?new directory}")
root=$(sed -n 's/^VERILATOR_ROOT = //p' "$pair/Vpackage.mk")
test -f "$root/include/verilated.h"
[[ $(tail -n 1 "$pair/sources.sha256") == *"/boot/pins/package.cpp" ]]
mkdir "$out"
sed '$d' "$pair/sources.sha256" > "$out/rtl.sha256"
sha256sum -c "$out/rtl.sha256"
sha256sum "$here/package.cpp" "$pair"/{Vpackage.h,Vpackage__ALL.a,verilated.o,verilated_threads.o} > "$out/input.sha256"
install -m 444 "$pair/Vpackage__ALL.a" "$out/"
cmp "$pair/Vpackage__ALL.a" "$out/Vpackage__ALL.a"
TMPDIR="$out" c++ -std=c++17 -O2 -pthread -I"$root/include" -I"$root/include/vltstd" -I"$pair" \
    "$here/package.cpp" "$out/Vpackage__ALL.a" "$pair/verilated.o" "$pair/verilated_threads.o" \
    -o "$out/Vpackage"
sha256sum -c "$out/input.sha256"
sha256sum -c "$out/rtl.sha256"
cmp "$pair/Vpackage__ALL.a" "$out/Vpackage__ALL.a"
sha256sum "$out/Vpackage" > "$out/package.sha256"
