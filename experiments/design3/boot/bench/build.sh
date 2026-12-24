#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Compile a previously checked package export without external libraries.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
net=$(realpath "${1:?export directory}")
out=$(realpath -m "${2:?new directory}")
mkdir "$out"
cd "$net"
sha256sum -c inputs.sha256 net.sha256
sha256sum "$here/package.py" "$here/../../live/words.py" >"$out/compiler.sha256"
python3 -B "$here/package.py" package.json "$out/model.c"
"${CLANG:-clang-19}" --target=wasm32-unknown-unknown -std=c11 -ffreestanding \
    -nostdlib -fno-vectorize -fno-slp-vectorize -O1 \
    -Wl,--no-entry,--strip-all,--export=boot,--export=pulse,--export=previous \
    "$out/model.c" -o "$out/package.wasm"
sha256sum -c inputs.sha256 net.sha256 "$out/compiler.sha256"
cd "$out"
sha256sum model.c package.wasm >built.sha256
