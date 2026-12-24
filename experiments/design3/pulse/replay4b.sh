#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Compatibility only. Use the exact published sources, driver and test in a fresh folder.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
chip=$(realpath "$1")
judge=$(realpath "$2")
work=$(realpath -m "$3")
ref=d369219d12dfeaa5d33544c8aad8f9f680310ed1
test "$(git -C "$chip" write-tree)" = 7b1f0c7a9351f63507c05f35999b32d04a915a90
git -C "$chip" diff --exit-code -- src sw verif/replay
test "$(git -C "$judge/dsview" rev-parse HEAD)" = 2e9e2c8e726df4ef5687d39b83d4f797cc44b574
git -C "$judge/dsview" diff --exit-code HEAD
for file in capture4.c build4b.sh
do
    git -C "$here" show "$ref:verif/heldout/$file" | cmp - "$judge/$file"
done
mkdir "$work"
cd "$work"
export PYTHONPATH="$chip/sw:$chip/verif/replay${MIMIC_EXTRA_PY:+:$MIMIC_EXTRA_PY}"
export REPLAY_SIM="$chip/verif/replay/obj_dir/Vreplay_top"
export DECODERS="$judge/dsview/libsigrokdecode4DSL/decoders" PYTHONDONTWRITEBYTECODE=1
test -x "$REPLAY_SIM" && test -x "$judge/capture4"
sha256sum "$REPLAY_SIM" "$judge/capture4" >tools.sha256
for name in fsi mipi_rffe iec
do
    script="verif/heldout/runs4b/$name"
    mkdir -p "$script"
    for file in driver.py "test_$name.py" "$name.pio"
    do
        git -C "$here" show "$ref:$script/$file" >"$script/$file"
    done
    sha256sum "$script"/* >"$name.sha256"
    mkdir "$name"
    export CAPTURE_DIR="$work/$name" REPLAY_LOG="$work/$name.tsv"
    ln -s "$judge/capture4" "$CAPTURE_DIR/capture4"
    "${INTERPRETER:-python3}" -Bu -m pytest --rootdir="$work" -p no:cacheprovider -p recorder \
        --tb=short -vv -s "$script/test_$name.py" >"$name.log" 2>&1 || {
            tail -n 12 "$name.log" |cut -c1-180
            exit 1
        }
    tail -n 3 "$name.log"
    sha256sum --check "$name.sha256"
    git -C "$here" show "$ref:verif/heldout/draw4/checks/$name/replay.tsv" | cmp - "$REPLAY_LOG"
done
sha256sum --check tools.sha256
python3 -BS "$here/compare4b.py" "$work" >comparison.json
