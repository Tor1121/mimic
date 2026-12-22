#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# One copy of each original test. Keep packaged and pinned decoders separate.
set -euo pipefail
lab="$(realpath "$(dirname "$0")/..")"
chip="$(realpath "${1:?staged chip}")"
folder="$(realpath -m "${2:?new results directory}")"
mode="${3:?common, device or heldout}"
prefix="${4:-}"
if [[ -n "$prefix" ]]; then prefix="$(realpath "$prefix")"; fi
interpreter="${TEST_PY:-python3}"
mkdir "$folder"
git -C "$chip" write-tree >"$folder/tree"
git -C "$chip" diff --quiet
export PYTHONDONTWRITEBYTECODE=1 PYTEST_ADDOPTS='-p no:cacheprovider'
export REPLAY_SIM="${REPLAY_SIM:-$chip/verif/replay/obj_dir/Vreplay_top}"
export REPLAY_LOG="$folder/$mode.tsv"
export IR_IRMP_40MHZ=1
sha256sum "$REPLAY_SIM" >"$folder/program.sha256"
"$interpreter" -c 'import pytest,sys;print(sys.version, pytest.__version__)'
cd "$chip/sw"
grep -lE 'MIMIC_DECODERS|^from test_device_protocols import .*\bpinned\b' tests/test_*.py >"$folder/device-files"
mapfile -t device < "$folder/device-files"
export PYTHONPATH="$chip/verif/replay:$chip/sw"
if [[ "$mode" != common ]]; then
    export PATH="${prefix:?supply the decoder prefix}/bin:$PATH"
    export LD_LIBRARY_PATH="$prefix/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
    export MIMIC_DECODERS="${MIMIC_DECODERS:-$prefix/libsigrokdecode/decoders}"
    export SIGROKDECODE_DIR="$MIMIC_DECODERS"
    test -d "$MIMIC_DECODERS/ir_irmp"
    sigrok-cli -P ir_irmp --show >"$folder/infrared.txt"
else
    unset MIMIC_DECODERS
fi
sigrok-cli --version | tee "$folder/sigrok"
check_files() {
    "$interpreter" -B -m pytest -q --color=no -rs -p recorder "$@" | tee -a "$folder/pytest.log"
}
case "$mode" in
    common) check_files tests "${device[@]/#/--ignore=}" ;;
    device) check_files "${device[@]}" ;;
    heldout)
        export PYTHONPATH="$PYTHONPATH:$chip/sw/tests"
        shopt -s nullglob
        runs=("$chip"/verif/heldout/runs{,2,3}/*/test_*.py)
        test "${#runs[@]}" = 39
        for file in "${runs[@]}"; do
            check_files "$file"
        done
        "$interpreter" "$chip/verif/replay/summary.py" "$REPLAY_LOG" >"$folder/heldout.md" ;;
    *) echo "Unknown replay scope" >&2; exit 2 ;;
esac
if grep -E '(^SKIPPED |[0-9]+ (skipped|xpassed|failed|errors?)[ ,])' "$folder/pytest.log"; then
    exit 1
fi
"$interpreter" -B "$lab/checks/receipt.py" "$mode" "$folder" | tee "$folder/receipt.json"
