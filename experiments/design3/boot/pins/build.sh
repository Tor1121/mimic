#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
here=$(dirname "$(realpath "$0")")
chip=$(realpath "${1:?staged E1}")
out=$(realpath -m "${2:?new directory}")
test "$(git -C "$chip" write-tree)" = 7b1f0c7a9351f63507c05f35999b32d04a915a90
test "$(git -C "$chip" write-tree --prefix=src/)" = 7239f6f45000627f9e97f9d0e987a4254d120329
git -C "$chip" diff --exit-code -- src sw
src="$chip/src"
top=tt_um_tor1121_mimic
sources=("$src/$top.v" "$src"/mimic_{core,sm,fifo,cfg,seq,crc,mrx,store,spi}.v)
mkdir "$out"
sha256sum "${sources[@]}" "$src"/mimic_regs.vh "$here/package.cpp" >"$out/sources.sha256"
verilator --cc --exe --build -j 1 -O3 --x-assign 0 --x-initial 0 -Wno-fatal \
    --Mdir "$out" -I"$src" --top-module "$top" --prefix Vpackage \
    "${sources[@]}" "$here/package.cpp" -CFLAGS "-std=c++17 -O2"
sha256sum --check "$out/sources.sha256"
sha256sum "$out/Vpackage" >"$out/package.sha256"
