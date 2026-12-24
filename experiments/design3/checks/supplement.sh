#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Complete an early archive with the four pin-plan proofs and pinned decoder replay.
set -euo pipefail
chip=$(realpath "${1:?staged chip}")
out=$(realpath -m "${2:?new results}")
mkdir "$out"
git -C "$chip" diff --quiet
git -C "$chip" write-tree >"$out/tree"
git -C "$chip" write-tree --prefix=src/ >"$out/src"
(
    cd "$chip/verif/formal"
    for i in 0 1 2 3; do
        sby -d "$out/plan-$i" pin_plan.sby "sm$i"
    done
) >"$out/pin.log" 2>&1
cd "$chip/sw"
export PYTHONDONTWRITEBYTECODE=1 PYTEST_ADDOPTS='-p no:cacheprovider'
export PYTHONPATH="$chip/verif/replay:$chip/sw" REPLAY_LOG="$out/repeat.tsv"
export REPLAY_SIM="$chip/verif/replay/obj_dir/Vreplay_top"
for d in caliper seven_segment; do
    test -d "${MIMIC_DECODERS:?pinned decoders}/$d"
    sigrok-cli -P "$d" --show >"$out/$d.txt"
done
"${TEST_PY:-python3}" -B -m pytest -q -rs -p recorder tests/test_board_limits.py \
   -k 'display_nine or caliper' >"$out/repeat.log" 2>&1
git -C "$chip" diff --quiet
git -C "$chip" write-tree | cmp - "$out/tree"
