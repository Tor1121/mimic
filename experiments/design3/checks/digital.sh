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
        python3 -B verif/formal/programs/run.py
        ;;
    common|device|heldout)
        if [[ "$suite" == common ]]; then
            make -C verif/replay check
        else
            make -C verif/replay
        fi
        bash "$lab/checks/replay.sh" "$chip" "$out/$suite" "$suite" "$prefix"
        ;;
    examples)
        (cd sw; python3 examples/dmx_demo.py "$out/dmx.vcd")
        cd verif/oracle
        npm ci --no-audit --no-fund
        "$interpreter" -B differential.py --cases 10000 --seed 1
        "$interpreter" -B differential.py --examples "${PIO_EXAMPLES:?}" --cases 3400
        "$interpreter" -B differential.py --examples "${PIO_THIRD_PARTY:?}" --cases 3000
        (cd ../../sw; PIO_EXAMPLES="$PIO_THIRD_PARTY" "$interpreter" -B -m pytest -q -rs tests/test_asm_vs_pioasm.py)
        ;;
    *) echo "Unknown suite $suite" >&2; exit 2 ;;
esac
git -C "$chip" diff --quiet
echo "completed $suite"
