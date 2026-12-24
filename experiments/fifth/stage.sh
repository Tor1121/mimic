#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
lab=$(realpath "$(dirname "$0")")
cd "$lab/../.."
sha256sum -c "$lab/patches.sha256"
base=d369219d12dfeaa5d33544c8aad8f9f680310ed1
dev=3791c57c931e6928c4a9f4f08437152a16cc941a
tt=$(realpath "${TT:-/workspace/mimic-tools/layout/tt}")
dest=$(realpath -m "${1:?fresh absolute directory}")
variant=${2:?control, full, shared or compact}
mkdir "$dest"
git archive "$base" | tar x -C "$dest"
git archive "$dev" experiments/two_crc/dev4 | tar x -C "$dest"
git -C "$tt" archive a329b99ef7e38e8c7953c06e2a02fb94bf67dbdd | (mkdir "$dest/tt"; tar x -C "$dest/tt")
cd "$dest"
if [[ $variant != control ]]; then
    git apply "$lab/../design2/fifth.patch"
    git apply "$lab/../design2/timing/edge.patch"
    git apply "$lab/guide.patch"
    case $variant in
        full) ;;
        shared|compact) git apply "$lab/$variant.patch" ;;
        *) exit 2 ;;
    esac
fi
git apply experiments/two_crc/dev4/flow.patch
./tt/tt_tool.py --create-user-config --pdk ihp-sg13cmos5l
sed -i 's/"OPENROAD_THREADS": 5,/"OPENROAD_THREADS": 2,/' src/config_merged.json
sha256sum src/*.v src/*.vh src/config*.json >source.sha256
mkdir -p runs/wokwi
# Scalar nets for independent UART peers. Only the testbench sees them.
sed '/^endmodule/i\  wire line0 = uio_out[0], line1 = uio_out[1], line2 = uio_out[2], line3 = uio_out[3], line4 = uio_out[4];' test/tb.v >test/ports.v
sed 's|$(PWD)/tb.v|$(PWD)/ports.v|' test/Makefile >test/ports.mk
