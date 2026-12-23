#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Run the full common set again using E2 software, including the 60 additional tests.
set -euo pipefail
chip=$(realpath "${1:?staged E2}")
mkdir "${2:?new output directory}"
out=$(realpath "$2")
git -C "$chip" diff --quiet
git -C "$chip" write-tree > "$out/tree"
export PYTHONDONTWRITEBYTECODE=1 PYTEST_ADDOPTS='-p no:cacheprovider' IR_IRMP_40MHZ=1
export REPLAY_SIM="$chip/verif/replay/obj_dir/Vreplay_top"
export REPLAY_LOG="$out/common.tsv"
sha256sum "$REPLAY_SIM" > "$out/program.sha256"
cd "$chip/sw"
export PYTHONPATH="$chip/verif/replay:$chip/sw"
# The pinned device modules are a separate full suite in the original split.
grep -lE 'MIMIC_DECODERS|^from test_device_protocols import .*\bpinned\b' tests/test_*.py > "$out/device-files"
mapfile -t device < "$out/device-files"
unset MIMIC_DECODERS
sigrok-cli --version > "$out/sigrok"
test -s "$out/sigrok"
python3 -B -m pytest -q --color=no -rs -p recorder tests "${device[@]/#/--ignore=}" | tee "$out/pytest.log"
grep -Eq '^2880 passed, 32 xfailed in ' "$out/pytest.log"
test "$(wc -l < "$out/common.tsv")" = 2912
