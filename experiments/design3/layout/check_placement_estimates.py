# SPDX-License-Identifier: Apache-2.0
"""Check the published single-corner diagnostic against its four reports per placement."""
from hashlib import sha256
import re

import pytest

import clock_compare
from restore import load
from routing.metal3 import HERE


def test_pre_route_placement_table():
    section = (HERE/"README.md").read_text().split("### What can the placement tell us about timing?\n")[1]
    section = section.split("\n## ",1)[0]
    names = set()
    rows = [line for line in section.splitlines() if line.startswith("| [")]
    for row in rows:
        label,*values = (s.strip() for s in row.strip("|").split("|"))
        profile, = re.findall(r"\(e1-49-(.+)-after-cts\.json\)",label)
        assert profile not in names
        names.add(profile)
        base = HERE / ("e1-49-"+profile)
        doc = load(HERE/f"{base.name}-after-cts.json")
        assert doc["profile"]==profile and doc["stage"]=="after-cts"
        assert doc["corner"]=="nom_typ_1p20V_25C"
        data = load(base.with_suffix(".json"))
        for key in ("version","src","pdk","requested"):
            assert doc[key]==data[key]
        if profile=="ndr-none":
            inputs = data["trials"][profile]["input_sha256"]
        elif profile=="groups8-m1":
            inputs = data["outputs"]["resizertimingpostcts"]
        else:
            inputs = load(HERE/f"{base.name}-route.json")["input_sha256"]
        assert doc["input_sha256"]==inputs
        metrics = {}
        keys = ["ws.max.rpt","ws.min.rpt","skew.max.rpt","skew.min.rpt"]
        assert set(doc["reports"])==set(keys)
        for key,value in zip(keys,values,strict=True):
            raw = doc["reports"][key]
            text = raw["text"]
            assert sha256(text.encode()).hexdigest()==raw["sha256"]
            arc = "setup" if "max" in key else "hold"
            field = "clock__skew__worst_"+arc if key.startswith("skew") else f"timing__{arc}__ws"
            name = field+"__corner:"+doc["corner"]
            result, = re.findall("^Writing metric "+name+": "+clock_compare.NUM+"$",text,re.M)
            assert float(result)==raw["metric"]
            metrics[name]=float(result)
            assert value.replace("−","-")==f"{float(result):+.6f}"
            if key.startswith("skew"):
                terms = clock_compare.parse_skew(text,doc["corner"],arc)
                assert abs(terms["skew"]-float(result))<1e-6
                assert set(clock_compare.clock_pins(text))=={"source","target"}
        with pytest.raises(ValueError):
            clock_compare.corner_metrics(metrics)
    assert names=={"ndr-none","init257","signal-m1","groups8","strips8","groups8-m1"}
