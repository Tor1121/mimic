#!/usr/bin/env bash
# Match the two decoder environments of the software job, replaying both.
set -euo pipefail
out=$(realpath "$1")
prefix=$(realpath "$2")
make -C verif/replay
cd sw
mapfile -t device < <(grep -lE 'MIMIC_DECODERS|^from test_device_protocols import .*\bpinned\b' tests/test_*.py)
(("${#device[@]}" > 0))
export PYTHONPATH=../verif/replay:.
# Keep bytecode out of the archived five-file test fixtures.
export PYTHONDONTWRITEBYTECODE=1
replay() {
    name=$1
    shift
    python3 -m pytest -q -rs -p recorder --junitxml="$out/$name.xml" "$@" | tee "$out/$name.log"
}
replay software tests "${device[@]/#/--ignore=}"
export PATH="$prefix/bin:$PATH"
export LD_LIBRARY_PATH="$prefix/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export MIMIC_DECODERS="$prefix/libsigrokdecode/decoders"
export SIGROKDECODE_DIR="$MIMIC_DECODERS"
replay devices "${device[@]}"
