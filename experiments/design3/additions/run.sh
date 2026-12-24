#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Run once per variant, in series. The input chip and upstream files stay untouched.
set -euo pipefail
here="$(realpath "$(dirname "$0")")"
repo="$(realpath "$here/../../..")"
lab="$(realpath "$here/..")"
variant="${1:?c2, d2 or e1}"
staged="$(realpath "${2:?directory of the staged chip with its replay simulator}")"
out="$(realpath -m "${3:?new results directory}")"
case "$variant" in c2|d2|e1) ;; *) echo "Expected c2, d2 or e1" >&2; exit 2 ;; esac
mkdir "$out"
chip="$out/chip"
mkdir "$chip"
upstream=21c88f7e7f1ed4f8cab09aa5172944507686d4cf
tree="$(python3 -B -c 'import json,sys;print(json.load(open(sys.argv[1]))["variants"][sys.argv[2]]["tree"])' "$lab/identity.json" "$variant")"
files=(sw/tests/test_additions.py sw/tests/test_fits.py sw/tools/fits.py docs/what-each-addition-buys.md)
git -C "$repo" archive "$tree" | tar -x -C "$chip"
for f in "${files[@]}"; do test ! -e "$chip/$f"; done
git -C "$repo" archive "$upstream" "${files[@]}" | tar -x -C "$chip"

export REPLAY_SIM="$staged/verif/replay/obj_dir/Vreplay_top"
export PYTHONDONTWRITEBYTECODE=1 PYTEST_ADDOPTS='-p no:cacheprovider'
unset PYTHONOPTIMIZE
python3 -B "$here/receipt.py" inputs "$variant" "$staged" "$out" >"$out/inputs.json"
export REPLAY_LOG="$out/recorder.tsv" PYTHONPATH="$chip/verif/replay:$chip/sw"
cd "$chip/sw"
{ time PYTHONPATH="$PYTHONPATH${TEST_PATH:+:$TEST_PATH}" "${TEST_PY:-python3}" -B -m pytest -q --color=no -rs -p recorder \
    tests/test_additions.py tests/test_fits.py; } 2>&1 | tee "$out/log"

cd "$here"
export REPLAY_LOG="$out/jobs.tsv" FIT_LOG="$out/jobs.jsonl"
export PYTHONPATH="$PYTHONPATH:$chip/sw/tests:$lab/overlap:$lab/report:$lab/loop:$repo"
{ time python3 -B -m pytest -q --color=no -rs -p recorder check48.py; } 2>&1 | tee "$out/jobs.log"
python3 -B "$here/receipt.py" verify "$variant" "$staged" "$out" | tee "$out/receipt.json"
