# SPDX-License-Identifier: Apache-2.0
"""The extrema from the named corners can differ from the unqualified metric."""
from pathlib import Path

import pytest

from check_clock_compare import build
import clock_compare as cc


def test_preplacement_control():
    control = cc.load(Path(__file__).with_name("routing")/"e1-49-skew-control.json")
    assert control["step"] == "12-openroad-staprepnr"
    assert control["version"] == cc.dev4.VERSION
    observed = control["metrics"]
    for arc,mode,worst in (("setup","max",max),("hold","min",min)):
        key = "clock__skew__worst_"+arc
        values = []
        for c in cc.CORNERS:
            text = control["reports"][c+"/skew."+mode+".rpt"]
            assert cc.clock_pins(text)["source"]["edge"] == "^"
            values.append(observed[key+"__corner:"+c])
            assert abs(cc.parse_skew(text,c,arc)["skew"]-values[-1]) <= .00000051
        assert observed[key] == observed[key+"__corner:nom_fast_1p32V_m40C"]
        assert worst(values) == observed[key+"__corner:nom_slow_1p08V_125C"]
        assert observed[key] != worst(values)
    with pytest.raises(ValueError):
        cc.read_sta(Path(__file__).parent/"routing")


def test_different_limiting_corners():
    rows = dict(zip(cc.CORNERS, (
        dict(setup_ns=1,hold_ns=.3,setup_skew_ns=.8,hold_skew_ns=-.2),
        dict(setup_ns=2,hold_ns=.2,setup_skew_ns=1,hold_skew_ns=-.3),
        dict(setup_ns=1,hold_ns=.1,setup_skew_ns=.9,hold_skew_ns=-.8))))
    a,b,c = cc.CORNERS
    assert cc.limiting(rows) == {
        "setup_ns":{"value":1,"corners":[a,c]}, "hold_ns":{"value":.1,"corners":[c]},
        "setup_skew_ns":{"value":1,"corners":[b]}, "hold_skew_ns":{"value":-.8,"corners":[c]}}
    rows[b]["setup_ns"] = float("nan")
    with pytest.raises(ValueError):
        cc.limiting(rows)
    del rows[b]
    with pytest.raises(ValueError):
        cc.limiting(rows)


@pytest.mark.parametrize("pin",["", " u/CLK ^ extra", " a/CLK +", " a/CLK ^\n1.0 source latency b/CLK ^"])
def test_reject_bad_pairs(pin):
    with pytest.raises(ValueError):
        cc.clock_pins("1.0 source latency"+pin+"\n-0.9 target latency q/CLK ^\n")


@pytest.mark.parametrize("old",[False, True])
def test_compare_pairs(tmp_path,old):
    a,b = tmp_path/"a",tmp_path/"b"
    build(a,"original",old=old)
    area = build(b)
    c = cc.CORNERS[0]
    rpt = area/c/"skew.min.rpt"
    rpt.write_text(rpt.read_text().replace("target latency b","target latency ram/A_CLK ^"))
    before,after = cc.read(a),cc.read(b)
    assert after["skew_pins"][c]["hold"]["target"]==dict(pin="ram/A_CLK",edge="^")
    changes = cc.compare(before,after)
    assert changes["same_reported_clock_pins"][c] == (
        dict(setup=None,hold=None) if old else dict(setup=True,hold=False))
    assert changes["worst_none_minus_half_ns"] == dict(
        setup_ns=.125,hold_ns=.125,setup_skew_ns=0,hold_skew_ns=0)
