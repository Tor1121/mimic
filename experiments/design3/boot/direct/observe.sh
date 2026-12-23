#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Optional internal observation. Link the existing Verilator objects untouched.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
chip=$(realpath "${1:?staged E1}")
sweep=$(realpath "${2:?sweep directory}")
out=$(realpath -m "${3:?new directory}")
build="$chip/verif/replay/obj_dir"
test "$(git -C "$chip" write-tree)" = 7b1f0c7a9351f63507c05f35999b32d04a915a90
git -C "$chip" diff --exit-code -- src verif/replay
mkdir "$out"
cd "$here"
root=$(sed -n 's/^VERILATOR_ROOT = //p' "$build/Vreplay_top.mk")
sha256sum "$build"/{Vreplay_top,Vreplay_top__ALL.a,verilated.o,verilated_threads.o} \
    observe.cpp >"$out/objects.sha256"
c++ -std=c++17 -O1 -pthread -I"$root/include" -I"$root/include/vltstd" \
    -I"$build" observe.cpp "$build/Vreplay_top__ALL.a" \
    "$build/verilated.o" "$build/verilated_threads.o" -o "$out/observe"
sha256sum --check "$out/objects.sha256"
python3 -B - "$sweep" "$out" <<'PY'
import sys
from edges import Path, samples, START, inputs, require, sha256, command_check, trials
sweep, out = map(Path, sys.argv[1:])
start = (sweep/"start.device").read_bytes()
require(len(start) == 16*(START+652) and sha256(start).hexdigest() == inputs()[1]["device"],
        "Changed prefix")
begin = 41835*16
prefix = samples(sweep, "valid-41865")[1][:begin]
with (out/"input.bin").open("xb") as tape:
    tape.write(start+prefix)
    for edge in range(41865, 41930):
        name = f"valid-{edge}"
        raw = samples(sweep, name)
        command_check(*raw, "ok", edge-30, bytes.fromhex(trials()[name][2]))
        require(raw[1][:begin] == prefix, "Changed prefix before publication")
        tape.write(raw[1][begin:41950*16])
PY
"$out/observe" "$out/input.bin" >"$out/trace.txt"
test "$(wc -l <"$out/trace.txt")" = 7476
sha256sum "$out"/{observe,input.bin,trace.txt} >"$out/run.sha256"
sha256sum -c "$out/run.sha256"
