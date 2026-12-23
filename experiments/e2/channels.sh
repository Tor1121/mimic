#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
here=$(realpath "$(dirname "$0")")
work=$(realpath "${1:?directory with staged e1 and base}")
for mode in e1 off dual; do
    chip=$work/base
    if [[ $mode == e1 ]]; then chip=$work/e1; fi
    out=$work/channel-$mode
    mkdir "$out"
    (
        export PYTHONPATH="$here:$here/../..:$chip/sw/tests"
        export CHANNEL_CAPTURE="$out/capture.json" CHANNEL_MODE=$mode
        cd "$chip/test"
        make SIM=icarus WAVES=0 FST=-none SIM_BUILD="$out/sim" COCOTB_TEST_MODULES=channel_pins \
            COCOTB_RESULTS_FILE="$out/result.xml" 2>&1 | tee "$out/log"
    )
done
PYTHONPATH="$work/base/sw:$work/base/sw/tests" python3 -B "$here/channel_review.py" "$work" \
    | tee "$work/channels.json"
