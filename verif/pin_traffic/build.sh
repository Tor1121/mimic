#!/bin/bash
# From repository root. Optionally pass a historical revision.
set -euo pipefail
dir=$(mktemp -d)
echo "Build directory $dir"
git archive "${1:-HEAD}" src | tar -x -C "$dir"
verilator --cc --exe --build -j 4 -O3 -CFLAGS "-O3" --Mdir "$dir/obj" \
    --top-module tt_um_tor1121_mimic -I"$dir/src" "$dir"/src/{tt_um_tor1121_mimic,mimic_*,RM_*1024x32*}.v \
    "$PWD/verif/pin_traffic/main.cpp" -o "$dir/traffic"
echo "$dir/traffic"
