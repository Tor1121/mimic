#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Independent jobs for each kind of proof or replay. Stage a fresh checkout.
set -euo pipefail
lab="$(realpath "$(dirname "$0")/..")"
chip="$(realpath "${1:?chip}")"
out="$(realpath -m "${2:?results directory}")"
suite="${3:?which suite}"
prefix="${4:-}"
interpreter="${TEST_PY:-python3}"
mkdir "$out"
exec > >(tee "$out/run.log") 2>&1
export PYTHONDONTWRITEBYTECODE=1 PYTEST_ADDOPTS='-p no:cacheprovider'
git -C "$chip" diff --quiet
git -C "$chip" write-tree | tee "$out/tree"
git -C "$chip" write-tree --prefix=src/ | tee "$out/src"
cd "$chip"
case "$suite" in
    formal)
        make lint
        (cd sw; python3 -B -m mimic.regs | cmp - ../src/mimic_regs.vh)
        python3 -B -m unittest discover -s verif/layout
        make formal
        (cd verif/formal;for m in mrx48 mrx_track; do sby -f "$m.sby" prove cover; done)
        (cd verif/formal; sby -f pin_plan.sby)
        python3 -B verif/formal/programs/run.py
        ;;
    common|device|heldout)
        if [[ "$suite" == common ]]; then
            make -C verif/replay check
        else
            make -C verif/replay
        fi
        bash "$lab/checks/replay.sh" "$chip" "$out/$suite" "$suite" "$prefix"
        if [[ "$suite" == device ]]; then
            # These four original cases have conditional decoder checks
            # in the common suite. Require the pinned decoders this time.
            export PATH="$prefix/bin:$PATH"
            export LD_LIBRARY_PATH="$prefix/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
            export MIMIC_DECODERS="${MIMIC_DECODERS:-$prefix/libsigrokdecode/decoders}"
            export SIGROKDECODE_DIR="$MIMIC_DECODERS"
            export PYTHONPATH="$chip/verif/replay:$chip/sw" REPLAY_LOG="$out/repeat.tsv"
            for d in caliper seven_segment; do
                test -d "$MIMIC_DECODERS/$d"
                sigrok-cli -P "$d" --show >"$out/$d.txt"
            done
            (cd sw; "$interpreter" -B -m pytest -q -rs -p recorder tests/test_board_limits.py \
                -k 'display_nine or caliper') | tee "$out/repeat.log"
            grep -Eq '^4 passed([, ]|$)' "$out/repeat.log"
            test "$(wc -l <"$out/repeat.tsv")" = 4
        fi
        ;;
    examples)
        (cd sw; python3 examples/dmx_demo.py "$out/dmx.vcd")
        cd verif/oracle
        npm ci --no-audit --no-fund
        test -x "${PIOASM:?}"
        "$interpreter" -B - <<'PY'
import os
from differential import example_programs
for var, expected in (("PIO_EXAMPLES", (34, 24)), ("PIO_THIRD_PARTY", (22, 11))):
    programs = example_programs(os.environ[var])
    counts = len(programs), len({name for name, _ in programs})
    if counts != expected:
        raise ValueError((var, counts, expected))
    print(var, *counts)
PY
        "$interpreter" -B differential.py --cases 10000 --seed 1
        "$interpreter" -B differential.py --examples "${PIO_EXAMPLES:?}" --cases 3400
        "$interpreter" -B differential.py --examples "${PIO_THIRD_PARTY:?}" --cases 3000
        (cd ../../sw; PIO_EXAMPLES="$PIO_THIRD_PARTY" "$interpreter" -B -m pytest -q -rs tests/test_asm_vs_pioasm.py) \
            | tee "$out/external-assembler.log"
        grep -Eq '^70 passed([, ]|$)' "$out/external-assembler.log"
        ;;
    *) echo "Unknown suite $suite" >&2; exit 2 ;;
esac
git -C "$chip" diff --quiet
echo "completed $suite"
