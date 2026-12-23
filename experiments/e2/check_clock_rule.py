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
    (meta / "kit.json").write_text(json.dumps({"root": "/sys/test_kit"}))
    fixed = {f"field{x}": x for x in range(425)}
    normalized = dict(fixed, DESIGN_DIR="<chip>/src", PDK_ROOT="<pdk>")
    raw = json.dumps(normalized, sort_keys=True, separators=(",", ":"))
    monkeypatch.setattr(rule, "RESOLVED", hashlib.sha256(raw.encode()).hexdigest())
    settings.update(fixed, DESIGN_DIR=str(tmp_path/"chip/src"), PDK_ROOT="/sys/test_kit")
    paths = [run / "resolved.json"]
    for step in ("37-openroad-cts", "41-openroad-globalrouting"):
        (run / step).mkdir()
        paths.append(run / step / "config.json")
    for p in paths:
        p.write_text(json.dumps(settings))
    assert rule.settings(tmp_path) == {k: settings[k] for k in (rule.NDR, rule.ITERS)}
    for p in paths:
        p.write_text(json.dumps({rule.NDR: "full", rule.ITERS: 4}))
        with pytest.raises(ValueError):
            rule.settings(tmp_path)
        p.write_text(json.dumps(settings))
    paths[0].write_text(json.dumps(dict(settings, field34=17)))
    with pytest.raises(ValueError):
        rule.settings(tmp_path)
    path = meta / "before-clock.json"
    path.write_text(path.read_text().replace("true", "false"))
    with pytest.raises(ValueError):
        rule.inputs(meta)


def test_signed_path_and_spread(tmp_path):
    state = {}
    log = []
    for sense, mode, value, printed in (("setup", "max", 2.008198553179518, "2.008198"),
                                        ("hold", "min", -.765432123, "-0.765432")):
        field = f"clock__skew__worst_{sense}__corner:test"
        state[field] = value
        (tmp_path / f"skew.{mode}.rpt").write_text(f"{printed} {sense} skew\n")
        log.append(f"%OL_METRIC_F {field} {value}\n")
    (tmp_path / "sta.log").write_text("".join(log))
    clock = tmp_path / "clock.rpt"
    clock.write_text("".join(f"{a} -> {b}\n1.0 1.5 latency\n   0.5 skew\n"
                             for a in ("rise", "fall") for b in ("rise", "fall")))
    result = rule.skew(tmp_path, "test", state, state)
    assert result["hold_ns"] == -.765432123 and result["setup_ns"] == 2.008198553179518
    assert result["latency"]["fall-rise"]["spread_ns"] == .5
    with pytest.raises(ValueError):
        rule.skew(tmp_path, "test", state, {**state, field: -value})
    clock.write_text(clock.read_text().replace("0.5 skew", "0.2 skew"))
    with pytest.raises(ValueError):
        rule.skew(tmp_path, "test", state, state)


def test_congestion(tmp_path, monkeypatch):
    policy = {rule.NDR: "none", rule.ITERS: 50}
    monkeypatch.setattr(rule, "settings", lambda _: policy)
    step = tmp_path / "chip/runs/wokwi/41-openroad-globalrouting"
    step.mkdir(parents=True)
    (step/"runtime.txt").write_text("00:02:03.456")
    path = step / "openroad-globalrouting.log"
    log = """[INFO GRT-0096] Final congestion report:
Metal1  0  0  0.00%  0 /  0 /  0
Metal2  8  6 75.00%  0 /  2 /  3
Metal3 20 10 50.00%  1 /  1 /  5
Metal4 12  6 50.00%  0 /  0 /  0
Total  40 22 55.00%  1 /  3 /  8
[INFO GRT-0018] Total wirelength: 100 um
[INFO GRT-0014] Routed nets: 10
"""
    path.write_text(log)
    with pytest.raises(ValueError):
        rule.global_route(tmp_path)
    (step/"state_out.json").write_text("{}")
    result = rule.global_route(tmp_path)
    assert result["overflow"] == 8 and result["settings"] == policy
    for old, new in ((" 3 /  8", " 3 /  7"), ("Metal2", "Metal3"),
                     ("Total  40", "Total  41"), ("Total  40 22", "Total  40 21")):
        path.write_text(log.replace(old, new))
        with pytest.raises(ValueError):
            rule.global_route(tmp_path)
