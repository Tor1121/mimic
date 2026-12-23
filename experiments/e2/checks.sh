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
python3 -B "$here/prove_latch.py" | tee "$work/latch-proof.log"
python3 -B "$here/partition.py" | tee "$work/partition.log"
python3 -B "$here/stage.py" "$work/formal"
bash "$here/../design3/checks/digital.sh" "$work/formal" "$work/properties" formal
python3 -B "$here/original.py" "$work" formal | tee "$work/proof-suite.json"
for name in e1 base; do
    chip=$work/$name
    make -C "$chip/verif/replay"
    (
        export PYTHONPATH="$here/../design3/overlap:$PWD:$chip/sw:$chip/sw/tests:$chip/verif/replay"
        export REPLAY_SIM="$chip/verif/replay/obj_dir/Vreplay_top"
        (cd "$chip/test" && PYTHONPATH="$here:$PYTHONPATH" make FST=-none \
            COCOTB_TEST_MODULES=forward_pins COCOTB_RESULTS_FILE=release.xml) | tee "$work/$name.toppin.log"
        for suite in live forward channels length; do
            REPLAY_LOG="$work/$name.$suite.tsv" python3 -B -m pytest -qx -s -p recorder \
                "experiments/e2/check_$suite.py" | tee "$work/$name.$suite.log"
        done
        if [[ $name == base ]]; then
            (cd "$chip/test" && PYTHONPATH="$here:$PYTHONPATH" make FST=-none \
                COCOTB_TEST_MODULES=reset_pins COCOTB_RESULTS_FILE=reset.xml) | tee "$work/reset-pins.log"
            REPLAY_LOG="$work/single.tsv" python3 -B -m pytest -qx -s -p recorder \
                experiments/e2/check_single.py | tee "$work/single.log"
            REPLAY_LOG="$work/control.tsv" python3 -B -m pytest -qx -s -p recorder \
                experiments/e2/check_{off,damage}.py | tee "$work/control.log"
        fi
    )
done
bash "$here/channels.sh" "$work"
python3 -B "$here/stage.py" --command "$work/portable"
python3 -B "$here/stage.py" --reply "$work/reply"
python3 -B "$here/stage.py" --board "$work/board"
(
    chip=$work/portable
    export PYTHONPATH="$here:$here/../design3/overlap:$PWD:$chip/sw:$chip/sw/tests:$chip/verif/replay"
    export REPLAY_SIM="$work/base/verif/replay/obj_dir/Vreplay_top"
    REPLAY_LOG="$work/portable.tsv" python3 -B -m pytest -qx -s -p recorder experiments/e2/check_image.py \
        | tee "$work/portable.log"
    REPLAY_LOG="$work/traffic.tsv" python3 -B -m pytest -qx -s -p recorder experiments/e2/check_traffic.py \
        | tee "$work/traffic.log"
    REPLAY_LOG="$work/skew.tsv" python3 -B -m pytest -qx -s -p recorder experiments/e2/check_skew.py \
        | tee "$work/skew.log"
    python3 -B "$here/skew.py" "$work" | tee "$work/skew.json"
    (cd "$chip/test" && make FST=-none COCOTB_TEST_MODULES=image_pins) | tee "$work/portable.pins.log"
)
for name in e1 reply board; do
    chip=$work/$name
    sim=$work/base
    if [[ $name == e1 ]]; then sim=$chip; fi
    (
        export PYTHONPATH="$here:$here/../design3/overlap:$PWD:$chip/sw:$chip/sw/tests:$sim/verif/replay"
        export REPLAY_SIM="$sim/verif/replay/obj_dir/Vreplay_top"
        REPLAY_LOG="$work/$name-guard.tsv" python3 -B -m pytest -qx -s -p recorder experiments/e2/check_reply.py \
            | tee "$work/$name-guard.log"
        if [[ $name == reply ]]; then
            REPLAY_LOG="$work/guarded.tsv" python3 -B -m pytest -qx -s -p recorder experiments/e2/check_skew.py \
                | tee "$work/guarded.log"
            python3 -B "$here/turnaround.py" "$work" | tee "$work/turnaround.json"
            python3 -B "$here/guarded.py" "$work" | tee "$work/guarded-direct.json"
            python3 -B "$here/reply_timing.py" "$work" "$work/timing" | tee "$work/timing.json"
            python3 -B "$here/board_check.py" "$work" "$work/board-port" | tee "$work/board-port.json"
            (cd "$chip/test" && make FST=-none COCOTB_TEST_MODULES=reply_pins COCOTB_RESULTS_FILE=reply.xml) \
                | tee "$work/reply-pins.log"
        elif [[ $name == board ]]; then
            cmp "$work/reply-guard.tsv" "$work/board-guard.tsv"
            (cd "$chip/test" && make FST=-none COCOTB_TEST_MODULES=reply_pins COCOTB_RESULTS_FILE=board.xml) \
                | tee "$work/board-pins.log"
        fi
    )
done
python3 -B "$here/routed.py" "$work" rtl | tee "$work/reply-pins.json"
bash "$here/tracking.sh" "$work"
python3 -B "$here/sweep.py" "$work" | tee "$work/sweep.json"
(cd "$work/base/sw" && PYTHONPATH=../verif/replay:.:tests REPLAY_LOG="$work/focused.tsv" \
    python3 -B -m pytest -q -p recorder tests/test_{crc_seed_paths,dual_crc}.py)
bash "$here/coincident.sh" "$work/base" "$work/probe"
for fault in clean usb eth both; do
    bash "$here/coincident.sh" "$work/base" "$work/probe-$fault" "$work/portable" "$fault"
done
PYTHONPATH="$here/../design3/overlap:$PWD:$work/base/sw:$work/base/sw/tests" \
    python3 -B "$here/capture.py" "$work/traces" --pack "$work"
python3 -B "$here/scope.py" "$work/traces" "$work/scope.svg"
cmp "$here/evidence/scope.svg" "$work/scope.svg"
cmp "$here/evidence/traces/summary.json" "$work/traces/summary.json"
for direct in every_bit job_offsets; do
    PYTHONPATH="$here:$here/../design3/overlap:$PWD:$work/portable/sw:$work/portable/sw/tests" \
        python3 -B "$here/$direct.py" "$work/base" | tee "$work/$direct.json"
done
python3 -B "$here/pico.py" "$work/e1" "$work/base" "$work/pico"
for storage in flop latch; do
    bash "$here/replay_capture.sh" "$work/base" "$here/evidence/traces" "$work/trace-$storage" "$storage"
    PYTHONPATH="$here" make -C "$work/e1/verif/lockstep" SRC="$work/base/src" STORAGE="$storage" \
        COCOTB_TEST_MODULES=off_lockstep COCOTB_RESULTS_FILE="$storage-off.xml" | tee "$work/$storage-off.log"
done
make -C "$work/base" lockstep COCOTB_TEST_MODULES=test_lockstep,test_isa_encodings,test_watchdog_pin,dual_crc
FST=-none python3 -B "$here/../design3/checks/pins.py" "$work/base" "$work/core-all" \
    lockstep edges two
FST=-none python3 -B "$here/../design3/checks/pins.py" "$work/base" "$work/core-latch" \
    lockstep edges two --storage latch
for storage in ff latch; do
    FST=-none python3 -B "$here/../design3/checks/pins.py" "$work/base" "$work/$storage-extra" \
        measured outputs order --storage "$storage"
done
python3 -B "$here/original.py" "$work" cores | tee "$work/core-suites.json"
# The immediate-issue option belongs to the separate D2 variant. Exercise
# its test on all three circuits. Check each XML, including the failure site.
python3 -B experiments/design3/stage.py --variant d2 "$work/issue-d2"
for storage in ff latch; do
    FST=-none python3 -B "$here/../design3/checks/pins.py" "$work/issue-d2" \
        "$work/issue-d2-$storage" issue --storage "$storage"
    for variant in e1 e2; do
        chip=$work/e1
        if [[ $variant == e2 ]]; then chip=$work/base; fi
        if FST=-none python3 -B "$here/../design3/checks/pins.py" "$chip" \
                "$work/issue-$variant-$storage" issue --storage "$storage"; then
            echo "Unexpected immediate issue on $variant" >&2
            exit 1
        fi
    done
done
python3 -B "$here/original.py" "$work" issue | tee "$work/issue.json"
python3 -B "$here/stage.py" "$work/pack"
FST=-none python3 -B "$here/../design3/checks/pins.py" "$work/pack" "$work/package-rtl" \
    pages chip additional features
FST=-none python3 -B "$here/../design3/checks/pins.py" "$work/base" "$work/links-rtl" \
    overlap reports retry recover timer return image
python3 -B "$here/original.py" "$work" packages | tee "$work/package-suites.json"
(cd "$work/base/test" && make COCOTB_TEST_MODULES=dual_crc_pins)
export REPLAY_SIM="$work/base/verif/replay/obj_dir/Vreplay_top"
make -C "$work/base/verif/replay" check 2>&1 | tee "$work/mutant.log"
bash "$here/../design3/checks/digital.sh" "$work/e1" "$work/pinned" device "${DECODERS:?pinned decoder prefix}"
for suite in common heldout; do
    bash "$here/../design3/checks/replay.sh" "$work/e1" "$work/$suite" "$suite" "${DECODERS:?pinned decoder prefix}"
done
mkdir "$work/native-model"
for suite in device heldout; do
    bash "$here/../design3/checks/replay.sh" "$work/base" "$work/native-model/$suite" "$suite" "$DECODERS"
done
bash "$here/native_common.sh" "$work/base" "$work/native-model/common"
python3 -B "$here/compare_runs.py" "$work" | tee "$work/both-models.json"
pages="$here/../design3/fair/programs.py"
python3 -B "$pages" capture "$work/e1" "$work/fair"
python3 -B "$pages" replay "$work/base" "$work/fair" > "$work/fair.json"
python3 -B "$here/legacy.py" "$work" pages | cmp - "$work/fair.json"
for group in additions deadlines quiet; do
    python3 -B "$here/legacy.py" "$work" "$group" > "$work/legacy-$group.json"
    python3 -B "$here/legacy.py" "$work" "$group" --check | cmp - "$work/legacy-$group.json"
done
bash "$here/quiet.sh" "$work"
bash "$here/../design3/checks/digital.sh" "$work/base" "$work/oracle" examples
python3 -B "$here/examples.py" "$work" | tee "$work/example-results.json"
