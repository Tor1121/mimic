#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Create a runner-owned directory. A stopped probe can leave a mode 0700
# scratch directory readable only in the image which ran the build.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
source "$here/../toolchain.sh"
work=$(realpath "${1:?build directory}")
out="$work/diagnostics"
mkdir "$out"
mkdir -p "$out/chip/runs/wokwi" "$out/evidence"
if [[ -f "$work/chip/flow.log" ]]; then
    cp "$work/chip/flow.log" "$out/chip/"
fi
shopt -s nullglob
for f in "$work"/evidence/*.err; do
    cp "$f" "$out/evidence/"
done
run="$work/chip/runs/wokwi"
if [[ ! -d "$run" || ! -f "$work/evidence/image.txt" ]]; then
    exit 0
fi
test "$(cat "$work/evidence/image.txt")" = "$image_id"
read_diagnostics() {
    docker run --rm --network none --read-only -i -v "$run:/reports:ro" \
        "$image_id" python3 -B - /reports "$@" < "$here/save_markers.py"
}
read_diagnostics --logs | tar -C "$out/chip/runs/wokwi" --no-same-owner -xf -
read_diagnostics > "$out/periodic-markers.tar.gz"
tar -tzf "$out/periodic-markers.tar.gz"
