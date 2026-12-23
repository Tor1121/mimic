#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Export the complete simulated package, including reset and the filtered SPI port.
set -euo pipefail
chip=$(realpath "${1:?staged E1}")
out=$(realpath -m "${2:?new export directory}")
top=tt_um_tor1121_mimic
test "$(git -C "$chip" write-tree)" = 7b1f0c7a9351f63507c05f35999b32d04a915a90
test "$(git -C "$chip" write-tree --prefix=src/)" = 7239f6f45000627f9e97f9d0e987a4254d120329
git -C "$chip" diff --exit-code -- src
src="$chip/src"
files=("$src/$top.v" "$src"/mimic_{core,sm,fifo,cfg,seq,crc,mrx,store,spi}.v)
mkdir "$out"
cd "$out"
sha256sum "${files[@]}" "$src"/*.vh >inputs.sha256
{
    printf 'read_verilog -I%s' "$src"
    printf ' %s' "${files[@]}"
    printf '\nhierarchy -check -top %s\n' "$top"
    printf 'proc\nflatten\nopt -full\ncheck -assert\n'
    printf 'memory -nomap\nopt -full\ncheck -assert\nwrite_json package.json\n'
} >capture.ys
yosys -Q -T capture.ys >capture.log
sha256sum -c inputs.sha256
sha256sum package.json >net.sha256
