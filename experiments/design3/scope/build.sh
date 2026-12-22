#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Build one unmodified package design for use in two separate instances.
set -euo pipefail
src=$(realpath "${1:?staged chip}")/src
out=$(realpath -m "${2:?new work directory}")
here=$(realpath "$(dirname "$0")")
mkdir "$out"
cd "$out"
sources=("$src"/mimic_*.v "$src"/tt_um_tor1121_mimic.v)
sha256sum "${sources[@]}" "$src"/*.vh "$here/wires.cc" >sources.txt
verilator --cc --exe --build --top-module tt_um_tor1121_mimic \
    --timescale 1ps/1ps --prefix Vchip -o wires -j 1 -Wno-fatal \
    -I"$src" "${sources[@]}" "$here/wires.cc"
sha256sum --check sources.txt
test -x obj_dir/wires
