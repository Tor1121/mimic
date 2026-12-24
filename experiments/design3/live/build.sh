#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Compile the staged, unmodified Verilog plus its existing replay wrapper.
set -euo pipefail
chip=$(realpath "$1")
out=$(realpath -m "$2")
here=$(realpath "$(dirname "$0")")
mkdir "$out"
cd "$out"
sources=()
for file in core sm fifo cfg seq crc mrx store; do
    sources+=("$chip/src/mimic_$file.v")
done
sources+=("$chip/verif/replay/replay_top.v")
sha256sum "${sources[@]}" "$chip"/src/*.vh "$here/words.py" >before.txt
{
    printf 'read_verilog -I%s/src' "$chip"
    printf ' %s' "${sources[@]}"
    printf '\nhierarchy -check -top replay_top\nproc\nflatten\nopt -full\ncheck -assert\n'
    printf 'memory -nomap\nopt -full\ncheck -assert\nwrite_json design.json\n'
} >export.ys
yosys -Q -T export.ys >yosys.log
python3 -B "$here/words.py" design.json model.c
"${CLANG:-clang-19}" --target=wasm32-unknown-unknown -std=c11 -ffreestanding \
    -nostdlib -fno-vectorize -fno-slp-vectorize -O1 \
    -Wl,--no-entry,--strip-all,--export=boot,--export=tick,--export=readback model.c -o replay.wasm
sha256sum --check before.txt
sim="$chip/verif/replay/obj_dir/Vreplay_top"
LIVE_WASM="$out/replay.wasm" node "$here/check.cjs" "$sim" >results.json
node "$here/stress.cjs" replay.wasm "$sim" >stress.json
python3 -B "$here/image.py" "$chip" replay.wasm image.json
