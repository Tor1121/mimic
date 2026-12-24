#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
chip=$(realpath "$1")
work=$(realpath -m "$2")
here=$(dirname "$(realpath "$0")")
mkdir "$work"
cd "$work"
src="$chip/src"
sha256sum "$src/mimic_spi.v" "$src"/*.vh "$here/port.py" "$here/../../live/words.py" >before.txt
cat >port.ys <<SCRIPT
read_verilog -I$src $src/mimic_spi.v
hierarchy -check -top mimic_spi
proc
flatten
opt -full
check -assert
write_json port.json
SCRIPT
yosys -Q -T port.ys >port.log
python3 -B "$here/port.py" port.json port.c
"${CLANG:-clang-19}" --target=wasm32-unknown-unknown -std=c11 -ffreestanding -nostdlib -O2 \
    -Wl,--no-entry,--strip-all,--export=reset_port,--export=receive port.c -o port.wasm
sha256sum --check before.txt
PYTHONPATH="$chip/sw" python3 -B "$here/setup_pair.py" "$chip" port.wasm setup.json
