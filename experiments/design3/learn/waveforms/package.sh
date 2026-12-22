#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Build two instances of the package, without modifying either source.
set -euo pipefail
src=$(realpath "$1")/src
out=$(realpath -m "$2")
here=$(realpath "$(dirname "$0")")
mkdir "$out"
cd "$out"
sources=("$src"/mimic_*.v "$src"/tt_um_tor1121_mimic.v)
sha256sum "${sources[@]}" "$src"/*.vh "$here/chain.cc" >sources.txt
verilator --cc --exe --build --top-module tt_um_tor1121_mimic \
    --timescale 1ps/1ps --prefix Vchip -o chain -j 1 -Wno-fatal \
    -I"$src" "${sources[@]}" "$here/chain.cc"
sha256sum --check sources.txt
test -x obj_dir/chain
