#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Use a fresh directory. Run from a complete checkout with the HDL,
# Python, decoder and program-test dependencies available.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
cd "$here/../.."
mkdir "${1:?new output directory}"
work=$(realpath "$1")
export PYTHONDONTWRITEBYTECODE=1
export PDK_CELLS=${PDK_ROOT:?}/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog
python3 -B experiments/design3/stage.py --variant e1 "$work/e1"
python3 -B "$here/stage.py" "$work/base"
python3 -B "$here/prove.py" | tee "$work/proof.log"
for name in e1 base; do
    chip=$work/$name
    make -C "$chip/verif/replay"
    (
        export PYTHONPATH="$here/../design3/overlap:$PWD:$chip/sw:$chip/sw/tests:$chip/verif/replay"
        export REPLAY_SIM="$chip/verif/replay/obj_dir/Vreplay_top"
        for suite in live forward channels; do
            REPLAY_LOG="$work/$name.$suite.tsv" python3 -B -m pytest -qx -s -p recorder \
                "experiments/e2/check_$suite.py" | tee "$work/$name.$suite.log"
        done
        if [[ $name == base ]]; then
            REPLAY_LOG="$work/control.tsv" python3 -B -m pytest -qx -s -p recorder \
                experiments/e2/check_{off,damage}.py | tee "$work/control.log"
        fi
    )
done
bash "$here/coincident.sh" "$work/base" "$work/probe"
python3 -B "$here/pico.py" "$work/e1" "$work/base" "$work/pico"
for storage in flop latch; do
    PYTHONPATH="$here" make -C "$work/e1/verif/lockstep" SRC="$work/base/src" STORAGE="$storage" \
        COCOTB_TEST_MODULES=off_lockstep COCOTB_RESULTS_FILE="$storage-off.xml" | tee "$work/$storage-off.log"
done
make -C "$work/base" lockstep COCOTB_TEST_MODULES=test_lockstep,test_isa_encodings,test_watchdog_pin,dual_crc
(cd "$work/base/test" && make COCOTB_TEST_MODULES=dual_crc_pins)
(cd "$work/e1/sw" && PYTHONPATH=../verif/replay:.:tests REPLAY_SIM="$work/base/verif/replay/obj_dir/Vreplay_top" \
    REPLAY_LOG="$work/programs.tsv" python3 -B -m pytest -q -ra -p recorder tests)
