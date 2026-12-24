# SPDX-License-Identifier: Apache-2.0
"""Exercise the all-net graph with the actual failing receiver and negative controls."""
from pathlib import Path
import json
import pytest

from rc1.all_guides import components, covered, fixed, uncovered

DIRECTIONS = {1:"HORIZONTAL",2:"VERTICAL",3:"HORIZONTAL",4:"VERTICAL"}
XS = list(range(0,1713601,7200))+[1724160]
YS = list(range(0,698401,7200))+[710640]


def test_actual_net_and_each_missing_link():
    raw = json.loads((Path(__file__).parent/"rc1/stopped-net.json").read_text())
    pins = {t["instance"]+"/"+t["pin"]:t["shapes"] for t in raw["contacts"]}
    rows = [(*r["layers"],r["box"],r["terminal"],r["jumper"],r["congested"])
            for r in raw["guides"]]
    groups, count = components(rows,XS,YS,DIRECTIONS)
    assert count==2 and len(rows)==95 and len(fixed(rows))==3
    assert groups[41,88,1]==groups[82,88,1]!=groups[83,88,1]
    assert uncovered(pins,rows)==[]
    # This hypothetical edit concerns the isolated net only. It must
    # never be sufficient to declare a full database fit for routing.
    short = (2,2,[590400,640800,604800,648000],False,False,False)
    retain = [r for r in rows if r!=short]
    change = [(2,3,[x,640800,x+7200,648000],False,False,False) for x in (590400,597600)]
    change.append((3,3,short[2],False,False,False))
    assert len(retain)==94 and fixed(retain+change)==fixed(rows)
    assert components(retain+change,XS,YS,DIRECTIONS)[1]==1
    for k in range(3):
        assert components(retain+change[:k]+change[k+1:],XS,YS,DIRECTIONS)[1]>1
    assert uncovered(pins,rows[:2]+rows[3:])==["_42294_/A2"]


def test_half_open_last_cell_and_layer_contacts():
    assert list(covered(XS,1713600,1724160))==[238]
    assert list(covered(YS,691200,710640))==[96,97]
    for low,high in ((-1,1),(0,0),(0,1724161),(20,10)):
        with pytest.raises(ValueError):
            covered(XS,low,high)
    via = [(2,3,[0,0,7200,7200],False,True,False)]
    assert fixed(via)==via
    assert uncovered({"touch":[(2,[7200,10,8000,20])],
                      "hit":[(3,[7199,10,8000,20])],
                      "miss":[(1,[20,10,30,20])]},via)==["miss","touch"]
    with pytest.raises(ValueError):
        components([(1,3,[0,0,7200,7200])],XS,YS,DIRECTIONS)
