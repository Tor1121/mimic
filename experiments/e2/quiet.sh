#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Run after legacy.py quiet. The archived monitor compares every sample and
# rejects two deliberately broken outputs on each link.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
old=$here/../design3
work=$(realpath "${1:?test directory}")
build=$work/quiet-build
out=$work/quiet-probe
FST=-none bash "$old/additions/no_host.sh" e1 "$work/legacy-e1-quiet"
bash "$old/bridge/build_switch.sh" "$work/base" "$build"
mkdir "$out"
verilator=$(sed -n 's/^VERILATOR_ROOT = //p' "$build/Vswitch_top.mk")
test -f "$verilator/include/verilated.h"
c++ -std=c++17 -O2 -pthread -I"$verilator/include" -I"$verilator/include/vltstd" \
    -I"$build" "$old/additions/disconnect.cpp" "$build/Vswitch_top__ALL.a" \
    "$build/verilated.o" "$build/verilated_threads.o" -o "$out/probe"
python3 -B "$here/quiet.py" "$work" --paired | tee "$work/quiet.json"
