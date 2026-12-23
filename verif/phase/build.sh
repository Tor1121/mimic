#!/usr/bin/env bash
set -euo pipefail
here=$(realpath "$(dirname "$0")")
src=$(realpath "$1")
out=$(realpath -m "$2")
mkdir -p "$out"
verilator --cc --exe --build -j 2 -O3 --x-assign 0 -Wno-fatal -Wno-DECLFILENAME \
    -CFLAGS '-fPIC -O2' -LDFLAGS '-shared -Wl,-Bsymbolic' \
    --Mdir "$out" -I"$src" --top-module replay_top "$here/../replay/replay_top.v" \
    "$src"/mimic_{core,sm,fifo,cfg,seq,crc,mrx,store}.v "$here/bridge.cpp" -o chip.so
