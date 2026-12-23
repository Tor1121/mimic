# SPDX-License-Identifier: Apache-2.0
"""Negative controls for post-detail diagnostics."""
import json

import pytest
from detailed import inputs, sample, skew_terms


def test_latencies_and_uncertainty():
    skew = """Clock clk
1.743634 source latency data_a/CLK ^
-2.621851 target latency data_b/CLK ^
-0.250000 clock uncertainty
0.000000 CRPR
"""
    skew_terms(skew, -1.128217)
    for wrong in (skew + skew, skew.replace("-0.25", "0.25"), skew[:-6]):
        with pytest.raises(ValueError):
            skew_terms(wrong, -1.128217)


@pytest.mark.parametrize("mode,minimum,floor", [("min", .147, .15), ("max", -.523, .50)])
def test_endpoint_limits(mode, minimum, floor):
    paths = f"report_checks -path_delay {mode} ({mode})\n Slow Corner \n"
    for group in ("clk", "asynchronous"):
        for i in range(1000):
            slack = minimum if group == "clk" and i == 12 else floor
            mark = "MET" if slack >= 0 else "VIOLATED"
            name = group + str(i)
            paths += (f"Startpoint: a\nEndpoint: {name}\nPath Group: {group}\nPath Type: {mode}\n"
                      f"3.1 v {name}/D (dff)\n3.1 data arrival time\n{slack:.6f} slack ({mark})\n")
    row = sample(paths.encode(), "Slow", mode, minimum)
    assert row["worst_pin"] == "clk12/D" and row["below_floor"] == 1
    assert row["negative"] == (minimum < 0)
    if mode == "min":
        assert row["below_preferred"] == 2000
    with pytest.raises(ValueError):
        sample(paths.replace("asynchronous", "clk").encode(), "Slow", mode, minimum)


def test_wrong_timing_database(tmp_path):
    rcx, sta = tmp_path / "58-openroad-rcx", tmp_path / "59-openroad-stapostpnr"
    rcx.mkdir()
    sta.mkdir()
    values = {}
    for key in ("def", "sdc", "nl", "pnl", "odb", "spef"):
        f = rcx / ("design." + key)
        f.write_text(key)
        values[key] = {"nom_*": str(f)} if key == "spef" else str(f)
    for f in (rcx / "state_out.json", sta / "state_in.json", sta / "state_out.json"):
        f.write_text(json.dumps(values))
    assert set(inputs(tmp_path, sta)) == set(values)
    (sta / "state_out.json").write_text(json.dumps({**values, "odb": values["def"]}))
    with pytest.raises(ValueError):
        inputs(tmp_path, sta)
