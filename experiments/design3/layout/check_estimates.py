# SPDX-License-Identifier: Apache-2.0
"""Keep the typical-only mid-flow controls apart from extracted measurements."""
from hashlib import sha256
from pathlib import Path

import pytest

import clock_compare as clocks
import grt_read
from restore import load


ROOT = Path(__file__).parent/"routing"


def read(trial, stage):
    data = load(ROOT/f"e1-49-{trial}-{stage}.json")
    first = load(ROOT/f"e1-49-{trial}.json")
    assert data["stage"]==stage and data["profile"]==trial
    assert all(data[k]==first[k] for k in ("version","pdk","requested","src"))
    if stage=="after-cts":
        expected = first["trials"][trial]["input_sha256"]
    else:
        expected = load(ROOT/f"e1-49-{trial}-repair.json")["output_sha256"]
    assert expected==data["input_sha256"]
    corner = data["corner"]
    assert corner=="nom_typ_1p20V_25C"
    values = {}
    for arc,suffix in [("setup","max"),("hold","min")]:
        for name,key in [("ws",f"timing__{arc}__ws"), ("skew",f"clock__skew__worst_{arc}")]:
            row = data["reports"][name+"."+suffix+".rpt"]
            text = row["text"]
            assert sha256(text.encode()).hexdigest()==row["sha256"]
            metric = key+"__corner:"+corner
            value = float(grt_read.match("^Writing metric "+metric+": "+clocks.NUM+"$",text,key))
            assert value==row["metric"]
            values[metric]=value
            if name=="skew":
                components = clocks.parse_skew(text,corner,arc)
                assert abs(value-components["skew"]) < 0.000001
                pins = clocks.clock_pins(text)
                assert pins["source"]["edge"] and pins["target"]["edge"]
            else:
                assert value==float(grt_read.match("^"+corner+": "+clocks.NUM+"$",text,key))
    # Even if a file includes the four numbers, a single corner is not signoff.
    with pytest.raises(ValueError):
        clocks.corner_metrics(values)
    return data


def test_identical_before_global_route():
    orig = read("original","after-cts")
    none = read("ndr-none","after-cts")
    assert orig["input_sha256"]["odb"]!=none["input_sha256"]["odb"]
    assert orig["reports"]==none["reports"]


def test_resized_ordinary_skew():
    post = read("ndr-none","after-global")
    before = read("ndr-none","after-cts")
    assert before["input_sha256"]["odb"] != post["input_sha256"]["odb"]
    hold = post["reports"]["skew.min.rpt"]
    assert hold["metric"]==pytest.approx(-0.893729,abs=1e-6)
    assert clocks.clock_pins(hold["text"])["source"]["pin"].endswith("u_sram/A_CLK")
