#!/bin/sh
set -eu
src=${2:-../../../../src}
verilator --cc --prefix Vchip --top-module tt_um_tor1121_mimic -I"$src" \
    "$src/tt_um_tor1121_mimic.v" --Mdir "$1" --exe "$PWD/chip.cpp" \
    -CFLAGS -fPIC -LDFLAGS -shared --build -j 4 -o chip.so
