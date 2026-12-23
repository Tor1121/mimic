# SPDX-License-Identifier: Apache-2.0
"""Record periodic markers without changing the layer settings or the DRT budget."""
import json

import pytest

import grt_profile as profiles


def test_signal_log_profile(tmp_path):
    src = tmp_path/"input.json"
    dst = tmp_path/"output.json"
    raw = dict(DRT_OPT_ITERS=60, RUN_LVS=True, PL_TIMING_DRIVEN=True,
               RUN_IRDROP_REPORT=True, PL_TARGET_DENSITY_PCT=49)
    src.write_text(json.dumps(raw))
    profiles.prepare(src, "signal-m1-logs", dst)
    cfg = json.loads(dst.read_bytes())
    assert cfg == raw|profiles.OPTIONS["signal-m1"]|dict(DRT_SAVE_DRC_REPORT_ITERS=5)
    assert profiles.identify(cfg) == "signal-m1-logs"
    assert profiles.identify(cfg|dict(GRT_OVERFLOW_ITERS=50),resolved=True) == "signal-m1-logs"
    for change in (dict(PL_SKIP_INITIAL_PLACEMENT=True), dict(RT_CLOCK_MIN_LAYER="Metal1"),
                   dict(DRT_SAVE_DRC_REPORT_ITERS=10), dict(DRT_SAVE_DRC_REPORT_ITERS=5.0)):
        with pytest.raises(ValueError):
            profiles.identify(cfg|change)
