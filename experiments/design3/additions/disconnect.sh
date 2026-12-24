#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Reuse the compiled serial harness. No changes to the archived reference programs.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
build=$(realpath "${1:?output of bridge/build_switch.sh}")
out=$(realpath -m "${2:?new directory}")
mkdir "$out"
sha256sum --check "$build/sources.sha256" > "$out/inputs.log"
verilator=$(sed -n 's/^VERILATOR_ROOT = //p' "$build/Vswitch_top.mk")
test -f "$verilator/include/verilated.h"
c++ -std=c++17 -O2 -pthread -I"$verilator/include" -I"$verilator/include/vltstd" \
    -I"$build" "$here/disconnect.cpp" "$build/Vswitch_top__ALL.a" \
    "$build/verilated.o" "$build/verilated_threads.o" -o "$out/probe"
python3 -B "$here/disconnect.py" "$build" "$out/probe" >"$out/proof.json"
cat "$out/proof.json"
