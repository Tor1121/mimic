#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Requires the E1 and E2 binaries from checks.sh and the guarded sweep.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
cd "$here/../.."
work=$(realpath "${1:?test directory}")
chip=$work/tracking
python3 -B "$here/stage.py" --tracking "$chip"
export E1_SIM=$work/e1/verif/replay/obj_dir/Vreplay_top
export E2_SIM=$work/base/verif/replay/obj_dir/Vreplay_top
export REPLAY_SIM=$E2_SIM E2_PRIMARY_ONLY=0 PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$here:$here/../design3/overlap:$PWD:$chip/sw:$chip/sw/tests:$work/base/verif/replay"

track_cases() {
    local name=$1
    shift
    test ! -e "$work/$name.tsv"
    REPLAY_LOG="$work/$name.tsv" python3 -B -m pytest -q -s -p no:cacheprovider -p recorder "$@" |
        tee "$work/$name.log"
}

track_cases track-test1 experiments/e2/check_tracking.py -k 'test_compare or test_length or test_broken'
track_cases track-patterns1 experiments/e2/check_tracking.py -k 'test_invalid or test_stuffing'
track_cases track-skew1 experiments/e2/check_skew.py
E2_PRIMARY_ONLY=1 REPLAY_SIM="$here/pair_replay.py" track_cases track-single1 experiments/e2/check_track_offsets.py
track_cases track-dual1 experiments/e2/check_track_offsets.py
for group in payloads clocks offsets; do
    python3 -B "$here/tracking_receipt.py" "$work" "$group" | tee "$work/tracking-$group.json"
done
python3 -B "$here/tracking_map.py" "$work" "$work/tracking.svg"
cmp "$here/evidence/tracking.svg" "$work/tracking.svg"
python3 -B "$here/tracking_bound.py" | tee "$work/track-bound.json"
python3 -B "$here/tracking_timing.py" "$chip" "$work/track-timing" | tee "$work/track-timing.json"
bash "$here/tracking_probes.sh" "$work/base" "$chip" "$work/track-probes"
gzip -dc "$here/evidence/silent/two.bin.gz" | cmp - "$work/track-probes/0-clean/job.bin"
(
    mkdir "$work/demo-one"
    cd "$work/demo-one"
    REPLAY_LOG="$PWD/test.tsv" E2_PRIMARY_ONLY=1 REPLAY_SIM="$work/track-probes/capture" \
        SIM="$here/pair_replay.py" python3 -B -m pytest -q -s -p no:cacheprovider -p recorder \
        "$here/check_track_offsets.py::test_start[333]"
    gzip -dc "$here/evidence/silent/one.bin.gz" | cmp - job.bin
)
python3 -B "$here/tracking_board.py" "$chip" "$work/track-probes" "$work/track-port" |
    tee "$work/track-port.json"
python3 -B "$here/tracking_errors.py" "$work/base" "$work/track-probes" | tee "$work/track-errors.json"
python3 -B "$here/jitter_bound.py" | tee "$work/jitter-bound.json"
python3 -B "$here/jitter.py" "$work/base" "$chip" "$work/track-probes" | tee "$work/jitter.json"
(cd "$chip/test" && make FST=-none COCOTB_TEST_MODULES=tracking_pins COCOTB_RESULTS_FILE=tracking.xml) |
    tee "$work/tracking-pins.log"
python3 -B "$here/routed.py" "$work" tracking-rtl | tee "$work/tracking-pins.json"
