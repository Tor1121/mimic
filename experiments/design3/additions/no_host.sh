#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Add only the upstream host-disconnect tests in a disposable tree.
set -euo pipefail
here="$(realpath "$(dirname "$0")")"
repo="$(realpath "$here/../../..")"
variant="${1:?c2, d2 or e1}"
out="$(realpath -m "${2:?new directory}")"
case "$variant" in c2|d2|e1) ;; *) exit 2 ;; esac
case "${SIM:-icarus}" in
    icarus) flags=(SIM=icarus COCOTB_PLUSARGS=-none) ;;
    verilator) flags=(SIM=verilator 'EXTRA_ARGS=--timing -Wno-fatal') ;;
    *) exit 2 ;;
esac
upstream=6034bc5cc17e9226092f7fc50cb24db48e83c659
tree="$(python3 -B -c 'import json,sys;print(json.load(open(sys.argv[1]))["variants"][sys.argv[2]]["tree"])' "$here/../identity.json" "$variant")"
files=(sw/tests/test_no_host.py sw/no_host test/no_host.py)
mkdir "$out"
chip="$out/chip"
mkdir "$chip"
git -C "$repo" archive "$tree" | tar -x -C "$chip"
for f in "${files[@]}"; do test ! -e "$chip/$f"; done
git -C "$repo" archive "$upstream" "${files[@]}" | tar -x -C "$chip"
unset PYTHONOPTIMIZE
export PYTHONDONTWRITEBYTECODE=1 PYTEST_ADDOPTS='-p no:cacheprovider'
cd "$chip/sw"
export PYTHONPATH="$PWD/board:$PWD/tests:$PWD/no_host"
PYTHONPATH="$PWD:$PYTHONPATH${TEST_PATH:+:$TEST_PATH}" "${TEST_PY:-python3}" -B -m pytest -q -rs --tb=short tests/test_no_host.py | tee "$out/model.log"
grep -q '7 passed' "$out/model.log"
cd "$chip/test"
export TRACE_DIR="$out/measured"
make COCOTB_TEST_MODULES=no_host SIM_BUILD=sim_build/no-host "${flags[@]}" | tee "$out/chip.log"
grep -q 'TESTS=2 PASS=2 FAIL=0 SKIP=0' "$out/chip.log"
python3 -B ../sw/no_host/audit.py "$TRACE_DIR"/{i2c,ethernet}.csv.gz | tee "$out/audit.log"
for name in i2c ethernet; do
    zcmp "$TRACE_DIR/$name.csv.gz" "../sw/no_host/traces/$name.csv.gz"
    gzip -cd "$TRACE_DIR/$name.csv.gz" | sha256sum
done
