# SPDX-License-Identifier: Apache-2.0
"""Negative controls on artificial data. No physical result is inferred."""
from copy import deepcopy

import pytest
from latches import census
from physical import validate, FAST, SLOW, TYP
from qualify import qualify


def metrics():
    zero = dict(setup=0, hold=0, cap=0, slew=0, fanout=0, unexplained=0)
    return dict(request=50, initial=50, setup_ns=1, hold_ns=.30,
                area_um2=1, macro_um2=1, cells=1, wire_um=1,
                disconnected=1, VPWR_connected=True, VGND_connected=True, VPWR_mV=3, VGND_mV=1,
                drc=0, open=0, antenna=0, antenna_pins=0, slew=0, cap=0, fanout=0, setup_fail=0,
                hold_fail=0, grid=0, design__lvs_error__count=0,
                corners={c: dict(**zero, setup_ns=1, hold_ns=.30) for c in (SLOW, FAST, TYP)})


@pytest.mark.parametrize("key", ["setup_ns", "hold_ns"])
@pytest.mark.parametrize("corner", [FAST, TYP, SLOW])
def test_margin(key, corner):
    row = metrics()
    assert validate(row)["margin"] == "preferred"
    at_limit = "preferred" if key == "setup_ns" else "floor"
    for delta, expected in ((0, at_limit), (-1e-9, "below floor")):
        value = (.50 if key == "setup_ns" else .15) + delta
        row["corners"][corner][key] = value
        if corner == (SLOW if key == "setup_ns" else FAST):
            row[key] = value
        assert validate(row)["margin"] == expected
    row["corners"][corner][key] = float("nan")
    with pytest.raises(ValueError):
        validate(row)


@pytest.mark.parametrize("key", ["drc", "antenna", "antenna_pins", "open", "slew", "cap", "fanout",
                                 "grid", "setup_fail", "hold_fail", "design__lvs_error__count"])
def test_violation(key):
    with pytest.raises(ValueError):
        validate(dict(metrics(), **{key: 1}))


def test_set():
    rows = [dict(src="x", metrics=dict(initial=d), min_hold_ns=.15, min_setup_ns=.5,
                 clock_rule={"CTS_APPLY_NDR": "none", "GRT_OVERFLOW_ITERS": 50},
                 verified_sha256=dict.fromkeys(("def", "gds", "odb"), d)) for d in (50, 51, 52)]
    assert qualify(rows) in rows
    for key, value in (("src", "y"), ("metrics", rows[1]["metrics"]),
                       ("clock_rule", {"CTS_APPLY_NDR": "half", "GRT_OVERFLOW_ITERS": 5}),
                       ("verified_sha256", rows[1]["verified_sha256"]),
                       ("min_setup_ns", .499999), ("min_hold_ns", .149999)):
        damaged = deepcopy(rows)
        damaged[0][key] = value
        with pytest.raises(ValueError):
            qualify(damaged)


def test_legacy_count_alone_insufficient():
    with pytest.raises(ValueError):
        census("".join(f"sg13cmos5l_dlhrq_1 u{i} (\n" for i in range(3161)))


@pytest.mark.parametrize("key", ["area_um2", "macro_um2", "cells", "wire_um"])
@pytest.mark.parametrize("bad", [0, -1, float("nan"), float("inf")])
def test_missing_measurement(key, bad):
    with pytest.raises(ValueError):
        validate(dict(metrics(), **{key: bad}))


@pytest.mark.parametrize("rail", ["VPWR", "VGND"])
def test_grid_and_drop(rail):
    for field, value in (("_connected", False), ("_mV", -1), ("_mV", float("inf"))):
        with pytest.raises(ValueError):
            validate(dict(metrics(), **{rail + field: value}))
