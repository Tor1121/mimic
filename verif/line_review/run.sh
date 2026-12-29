#!/usr/bin/env bash
# Run from any directory. Keep build products out of the checkout.
set -eu
cd "$(dirname "$0")/../.."
build=$(mktemp -d)
echo "Build in $build"
verilator --cc --exe --build -j 4 -Wno-SIDEEFFECT --Mdir "$build" --top-module tt_um_tor1121_mimic \
  -Isrc src/tt_um_tor1121_mimic.v src/mimic_*.v "$PWD/verif/line_review/pins.cpp" -o pins
"$build/pins"
PYTHONPATH=sw python3 verif/line_review/model_cases.py
