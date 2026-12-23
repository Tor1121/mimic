#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Replay archived core traces using either configuration memory implementation.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
chip=$(realpath "${1:?staged dual-CRC tree}")
root=$(realpath "${2:?archive directory}")
out=${3:?new replay directory}
case "${4:?flop or latch}" in
    flop) defines=() ;;
    latch) defines=(-DE2_LATCH_TRACE) ;;
    *) exit 2 ;;
esac
tree=$(python3 -B -c 'import json,sys; print(json.load(open(sys.argv[1]))["layers"][0][2])' "$here/identity.json")
git -C "$chip" diff --quiet "$tree" -- src verif/replay/replay_top.v
mkdir "$out"
cd "$out"
iverilog -g2012 -s coincident -I"$chip/src" "${defines[@]}" -o job.vvp "$here/coincident.sv" \
    "$chip/verif/replay/replay_top.v" "$chip"/src/mimic_{core,sm,fifo,cfg,seq,crc,mrx,store}.v
for fault in clean usb eth both; do
    (
        echo "$fault"
        mkdir "$fault"
        cd "$fault"
        python3 -B - "$root/$fault/job.bin.gz" <<'PY'
from pathlib import Path
import gzip,sys
data=gzip.decompress(Path(sys.argv[1]).read_bytes())
if not data or len(data)%16:
    sys.exit("Incomplete trace")
with open("job.hex","x") as f:
    for n in range(0,len(data),16):
        print(data[n:n+16][::-1].hex(), file=f)
PY
        vvp ../job.vvp
        gzip -dc "$root/$fault/shifts.txt.gz" | cmp - shifts.txt
        sha256sum shifts.txt
    )
done
echo "$4 matched every bus read, pad sample and recorded shift"
