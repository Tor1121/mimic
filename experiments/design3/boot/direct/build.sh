#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Link two instances of the unmodified E1 register-level replay model.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
chip=$(realpath "${1:?staged E1}")
out=$(realpath -m "${2:?new directory}")
build="$chip/verif/replay/obj_dir"
test "$(git -C "$chip" write-tree)" = 7b1f0c7a9351f63507c05f35999b32d04a915a90
test "$(git -C "$chip" write-tree --prefix=src/)" = 7239f6f45000627f9e97f9d0e987a4254d120329
git -C "$chip" diff --exit-code -- src verif/replay
test -s "$build/Vreplay_top__ALL.a"
mkdir "$out"
root=$(sed -n 's/^VERILATOR_ROOT = //p' "$build/Vreplay_top.mk")
test -s "$root/include/verilated.h"
sha256sum "$build"/{Vreplay_top,Vreplay_top__ALL.a,verilated.o,verilated_threads.o} \
    "$here/wire.cpp" >"$out/objects.sha256"
c++ -std=c++17 -O2 -pthread -I"$root/include" -I"$root/include/vltstd" \
    -I"$build" "$here/wire.cpp" "$build/Vreplay_top__ALL.a" \
    "$build/verilated.o" "$build/verilated_threads.o" -o "$out/wire"
sha256sum --check "$out/objects.sha256"
sha256sum "$out/wire" >"$out/wire.sha256"
