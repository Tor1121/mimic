# SPDX-License-Identifier: Apache-2.0
"""Damage controls for the clock-spacing comparison."""
import gzip
from hashlib import sha256
import json
from pathlib import Path

import pytest

import grt_read
import spacing

HEADER = "VERSION 5.8 ;\nUNITS DISTANCE MICRONS 1000 ;\n"
BODY = """NETS 3 ;
    - clk ( PIN clk )
      ( buffer A ) + USE CLOCK ;
    - leaf ( buffer X ) + USE CLOCK ;
    - data ( cell A ) + USE SIGNAL ;
END NETS
END DESIGN
"""
RULES = "NONDEFAULTRULES 1 ;\n"+spacing.RULE.format(0)+"END NONDEFAULTRULES\n"
TAG = " + NONDEFAULTRULE CTS_NDR_0"
PLAIN = (HEADER+BODY).encode()
HALF = (HEADER+RULES+BODY.replace("CLOCK","CLOCK"+TAG,1)).encode()


def test_spacing_only():
    assert spacing.isolate(PLAIN,HALF)==dict(
        clock_nets=2,definitions=1,assignments=1,rule_by_net={"clk":0})


@pytest.mark.parametrize("old,new",[
    ("Metal3 WIDTH 200 SPACING 420","Metal3 WIDTH 200 SPACING 410"),
    ("cell A","cell B"),
    ("SIGNAL","SIGNAL"+TAG),
    ("USE CLOCK"+TAG,"USE CLOCK"+TAG[:-1]+"1"),
    ("NETS 3 ;","NETS 2 ;"),
    ("leaf","clk"),
])
def test_reject_other_differences(old,new):
    damaged=HALF.replace(old.encode(),new.encode())
    assert damaged!=HALF
    with pytest.raises(ValueError):
        spacing.isolate(PLAIN,damaged)


def test_cost_change_is_separate_from_def():
    after = HALF.replace(b"CTS_NDR_0 ;",b"CTS_NDR_0\n      + ROUTED Metal3 ( 1 2 ) ( * 4 ) ;")
    assert after!=HALF
    kept = spacing.check_route(after,{"clk":0},["clk"])
    assert kept["softened_still_assigned"]==1 and not kept["missing_after"]
    removed = spacing.check_route(PLAIN,{"clk":0},["clk"])
    assert removed["softened_still_assigned"]==0 and removed["missing_after"]==["clk"]


@pytest.mark.parametrize("nets",[["clk","clk"],["data"]])
def test_reject_wrong_cost_change(nets):
    with pytest.raises(ValueError):
        spacing.check_route(HALF,{"clk":0},nets)


def test_archived_e1_routes():
    root = Path(__file__).parent/"routing"
    inputs = json.loads((root/"e1-49-spacing.json").read_bytes())
    rules = inputs["spacing"]
    assert len(rules["rule_by_net"])==rules["assignments"]==91
    before = inputs["before_route"]["sha256"]
    half = None
    common = None
    for profile in (*grt_read.TRIALS,"original"):
        stem = root/("e1-49-"+profile)
        path = stem.with_suffix(".json")
        if not path.exists() and profile!="ndr-none":
            assert not stem.with_suffix(".log.gz").exists()
            continue
        doc = json.loads(path.read_bytes())
        record = doc.pop("trials")
        assert list(record)==[profile]
        trial = record[profile]
        assert doc["version"]=="3.1.0.dev4" and doc["requested"]==49
        common = common or doc
        assert doc==common
        raw = gzip.decompress(stem.with_suffix(".log.gz").read_bytes())
        assert sha256(raw).hexdigest()==trial["evidence"]["openroad-globalrouting.log"]
        for k,value in grt_read.log_metrics(raw.decode(),profile).items():
            assert trial[k]==value
        for key in ("nl","sdc"):
            assert trial["input_sha256"][key]==before[key]
        if profile!="ndr-none":
            half = half or trial["input_sha256"]
            assert trial["input_sha256"]==half
            relaxed = trial["relaxed"]
            assert len(set(relaxed))==len(relaxed)
            assert set(relaxed)<=rules["rule_by_net"].keys()
