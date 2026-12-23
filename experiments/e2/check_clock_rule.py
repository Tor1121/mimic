# SPDX-License-Identifier: Apache-2.0
"""Synthetic controls for the additional E2 clock checks."""
import hashlib
import json

import pytest
import clock_rule as rule


def inputs(tmp_path, monkeypatch, changes):
    base = dict(PL_TARGET_DENSITY_PCT=50, CLOCK_PERIOD=20.833333, CHECK_POWER=True)
    meta = tmp_path / "evidence"
    meta.mkdir()
    monkeypatch.setattr(rule, "BASE", hashlib.sha256(json.dumps(base).encode()).hexdigest())
    base["PL_TARGET_DENSITY_PCT"] = 52
    (meta / "before-clock.json").write_text(json.dumps(base))
    (meta / "config_merged.json").write_text(json.dumps({**base, **changes}))
    return meta


@pytest.mark.parametrize("bad", [{}, {rule.NDR: "half"}, {rule.NDR: "none", rule.ITERS: 5},
                                 {rule.NDR: "none", "CHECK_POWER": False}, {rule.ITERS: 25},
                                 {rule.NDR: "none", "CLOCK_PERIOD": 21}])
def test_other_changes(tmp_path, monkeypatch, bad):
    meta = inputs(tmp_path, monkeypatch, bad)
    with pytest.raises(ValueError):
        rule.inputs(meta)


@pytest.mark.parametrize("change,settings", [
    ({rule.NDR: "none"}, {rule.NDR: "none", rule.ITERS: 50}),
    ({rule.ITERS: 5}, {rule.NDR: "half", rule.ITERS: 5}),
])
def test_effective(tmp_path, monkeypatch, change, settings):
    meta = inputs(tmp_path, monkeypatch, change)
    run = tmp_path / "chip/runs/wokwi"
    run.mkdir(parents=True)
    paths = [run / "resolved.json"]
    for step in ("37-openroad-cts", "41-openroad-globalrouting"):
        (run / step).mkdir()
        paths.append(run / step / "config.json")
    for p in paths:
        p.write_text(json.dumps(settings))
    assert rule.settings(tmp_path) == settings
    for p in paths:
        p.write_text(json.dumps({rule.NDR: "full", rule.ITERS: 4}))
        with pytest.raises(ValueError):
            rule.settings(tmp_path)
        p.write_text(json.dumps(settings))
    path = meta / "before-clock.json"
    path.write_text(path.read_text().replace("true", "false"))
    with pytest.raises(ValueError):
        rule.inputs(meta)


def test_signed_path_and_spread(tmp_path):
    state = {}
    for sense, mode, value in (("setup", "max", .123456789), ("hold", "min", -.765432123)):
        field = f"clock__skew__worst_{sense}__corner:test"
        state[field] = value
        (tmp_path / f"skew.{mode}.rpt").write_text(
            f"Writing metric {field}: {value}\n{value:.6f} {sense} skew\n")
    clock = tmp_path / "clock.rpt"
    clock.write_text("".join(f"{a} -> {b}\n1.0 1.5 latency\n   0.5 skew\n"
                             for a in ("rise", "fall") for b in ("rise", "fall")))
    result = rule.skew(tmp_path, "test", state, state)
    assert result["hold_ns"] == -.765432123 and result["setup_ns"] == .123456789
    assert result["latency"]["fall-rise"]["spread_ns"] == .5
    with pytest.raises(ValueError):
        rule.skew(tmp_path, "test", state, {**state, field: -value})
    clock.write_text(clock.read_text().replace("0.5 skew", "0.2 skew"))
    with pytest.raises(ValueError):
        rule.skew(tmp_path, "test", state, state)
