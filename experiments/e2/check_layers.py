# SPDX-License-Identifier: Apache-2.0
"""Reject mismatched layer ranges, clocks, input states and frozen guide sources."""
import json
from pathlib import Path

import pytest

from check_clock_rule import inputs
import clock_rule as rule
from signal_floor import changed, layers
from stage import guide_inputs


def test_explicit_layer_record(tmp_path, monkeypatch):
    request = {"CTS_APPLY_NDR": "none", **rule.SIGNAL_M1}
    meta = inputs(tmp_path, monkeypatch, request)
    with pytest.raises(ValueError):
        rule.inputs(meta)
    record = meta / "signal-m1.json"
    record.write_text(json.dumps(request))
    assert rule.inputs(meta) == {"CTS_APPLY_NDR": "none", "GRT_OVERFLOW_ITERS": 50}
    config = meta / "config_merged.json"
    start = json.loads(config.read_text())
    for edit in ({"RT_MIN_LAYER": "Metal2"}, {"RT_CLOCK_MIN_LAYER": None},
                 {"GRT_ADJUSTMENT": .25}, {"GRT_OVERFLOW_ITERS": 5}, {"CTS_APPLY_NDR": "half"}):
        config.write_text(json.dumps(start | edit))
        with pytest.raises(ValueError, match="layer policy"):
            rule.inputs(meta)


def test_resolved_hash(tmp_path, monkeypatch):
    import hashlib
    fixed = {f"k{n}": n for n in range(423)}
    reference = dict(fixed, DESIGN_DIR="<chip>/src", PDK_ROOT="<pdk>", **rule.STANDARD)
    original = json.dumps(reference, sort_keys=True, separators=(",", ":"))
    monkeypatch.setattr(rule, "RESOLVED", hashlib.sha256(original.encode()).hexdigest())
    observed = dict(fixed, DESIGN_DIR=str(tmp_path / "src"), PDK_ROOT="/sys/test_kit",
                    CTS_APPLY_NDR="none", GRT_OVERFLOW_ITERS=50, **rule.SIGNAL_M1)
    rule.unchanged(observed, tmp_path, "/sys/test_kit", signal_m1=True)
    with pytest.raises(ValueError):
        rule.unchanged(observed, tmp_path, "/sys/test_kit")
    for edit in ({"k22": -1}, rule.STANDARD, {"CTS_APPLY_NDR": "half"}, {"GRT_OVERFLOW_ITERS": 5}):
        with pytest.raises(ValueError):
            rule.unchanged(observed | edit, tmp_path, "/sys/test_kit", signal_m1=True)


def test_summary(tmp_path):
    config = dict(path="/a/chip/src", other="KEEP", **rule.STANDARD)
    fixed = changed(config, "/a/chip", "/b/chip", rule.SIGNAL_M1)
    assert fixed == dict(path="/b/chip/src", other="KEEP", **rule.SIGNAL_M1)
    report = tmp_path / "openroad-globalrouting.log"
    report.write_text("[INFO GRT-0096] Final congestion report:\n" + "".join(
        f"{n}  5  2  40.00%   1 /  1 /  2\n" for n in ("Metal1", "Metal2", "Metal3", "Metal4", "Total")))
    assert layers(tmp_path)["Metal1"]["hmax"] == 1
    report.write_text(report.read_text().replace("Metal4", "Metal3"))
    with pytest.raises(ValueError, match="Missing layer"):
        layers(tmp_path)


def test_frozen_inputs():
    spec = json.loads(Path(__file__).with_name("dev4.json").read_bytes())
    actual = guide_inputs(spec)
    assert b"block.getTech()" in actual and b"block.getDb(" not in actual
    for path in spec["guide_inputs"]:
        wrong = dict(spec, guide_inputs=spec["guide_inputs"] | {path: "0" * 64})
        with pytest.raises(ValueError):
            guide_inputs(wrong)
