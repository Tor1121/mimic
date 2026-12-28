#!/bin/sh
# Build outside the checkout. Run with the repository's Verilator on PATH.
set -eu
cd "$(dirname "$0")"
obj=${1:-/tmp/third-core}
mkdir -p "$obj"
src=../../src
verilator --cc --exe --build -j 3 -O3 -Wno-fatal --public-flat-rw \
    --Mdir "$obj" --top-module tb_core -I"$src" ../lockstep/tb_core.v \
    "$src"/mimic_core.v "$src"/mimic_sm.v "$src"/mimic_fifo.v "$src"/mimic_cfg.v \
    "$src"/mimic_seq.v "$src"/mimic_crc.v "$src"/mimic_mrx.v "$src"/mimic_store.v \
    "$PWD/third.cpp" -CFLAGS "-O2 -fPIC" -LDFLAGS "-shared" -o third.so
