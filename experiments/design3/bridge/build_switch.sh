#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
src=$(realpath "${1:?staged source tree}/src")
out=$(realpath -m "${2:?new simulator directory}")
here=$(dirname "$(realpath "$0")")
mkdir "$out"
sources=("$src"/mimic_{core,sm,fifo,cfg,seq,crc,mrx,store,spi}.v)
sha256sum "${sources[@]}" "$src"/mimic_regs.vh "$here"/switch{_top.v,.cpp} >"$out/sources.sha256"
verilator --cc --exe --build -j 1 -O3 --x-assign 0 -Wno-fatal -Wno-DECLFILENAME \
    -Wno-UNUSEDPARAM -Wno-UNUSEDSIGNAL --Mdir "$out" -I"$src" --top-module switch_top \
    "$here/switch_top.v" "${sources[@]}" "$here/switch.cpp" -CFLAGS -O2
sha256sum -c "$out/sources.sha256"
test -x "$out/Vswitch_top"
