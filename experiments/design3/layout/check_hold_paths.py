# SPDX-License-Identifier: Apache-2.0
"""Independent checks for full path lists, timing corners and hold pin records."""
from copy import deepcopy
from hashlib import sha256

import pytest

from hold_paths import CORNERS, combine, evaluate, pin_list, same_request, scan


def path(name, group, slack):
    return f"""Startpoint: _400_
Endpoint: {name}
Path Group: {group}
Path Type: min

             3.1350 v {name}/D (dff)
             3.1350   data arrival time
               1.00   data arrival time
             {slack:.6f}   slack (MET)

"""


def report():
    return ("report_checks -path_delay min (Hold)\n=== "+CORNERS[0]+" Corner ===\n"+
            path("u1", "clk", .22)+path("u2", "clk", .21)+
            path("u3", "asynchronous", .9)+path("u4", "asynchronous", .95))


def test_slacks_not_sorted():
    data, groups = scan(report().encode(), CORNERS[0], "min", .21, 2)
    assert data["u2/D"] == (.21, "dff") and groups["clk"] == dict(paths=2, min_ns=.21,
                                                                 max_ns=.22, decreases=1)


@pytest.mark.parametrize("change", [
    ("0.210000", "0.217000"),
    ("u3/D", "u4/D"),
    ("Startpoint: _400_", "Other: _400_"),
    ("asynchronous", "clk"),
    ("0.220000   slack", "0.220000   missing"),
    ("Path Type: min", "Path Type: max"),
    ("-path_delay min", "-path_delay max"),
    (CORNERS[0], CORNERS[1]),
    ("data arrival time", "incomplete")])
def test_wrong_path(change):
    raw = report().replace(*change).encode()
    with pytest.raises(ValueError):
        scan(raw, CORNERS[0], "min", .21, 2)


def test_missing_is_unknown():
    a = {"p": (.22, "ff"), "r": (.30, "ff")}
    b = {"q": (.21, "ff"), "r": (.28, "ff")}
    early = combine([a,b])
    assert early["r"] == (.28, "ff") and len(early) == 3
    late = {"p": (1.19, "ff")}
    pick = dict(p="small", r="medium")
    assert pin_list(pick) == b"p small\nr medium\n"
    seen = evaluate(early, late, pick, dict(p="medium", q="long"))
    assert seen["different_when_using_all_corners"] == ["p","q","r"]
    assert seen["setup_missing"] == 1 and seen["setup_seen"] == 1
    assert seen["tightest_setup"] == seen["below_1p200_ns"][0]
    assert seen["by_type"]["medium"]["setup_min_ns"] is None
    with pytest.raises(ValueError, match="Different endpoint type"):
        combine([a, {"r": (.50,"gate")}])


@pytest.mark.parametrize("name", ["report_hashes", "inputs_sha256", "request", "guard_ns",
                                  "reset_guard_ns", "base", "src", "selection_sha256", "selected"])
def test_selection(name):
    digest = sha256(b"report").hexdigest()
    record = {"base": "a"*40, "src": "3"*40, "request": 49, "report_hashes": {"a": digest},
              "selection_sha256": digest, "selected": 2, "guard_ns": .33, "reset_guard_ns": .4,
              "delay_types": {"short": 2}, "ports": {"D": 2}, "hold_paths": 2000,
              "setup_paths": 2000, "below_target": 2, "paired_window": True,
              "inputs_sha256": {"nl": digest}}
    same_request(record, record)
    bad = deepcopy(record)
    if name in ("report_hashes","inputs_sha256"):
        bad[name][next(iter(bad[name]))] = "1"*64
    else:
        bad[name] = None
    with pytest.raises(ValueError):
        same_request(bad, record)
