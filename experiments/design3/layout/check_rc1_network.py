# SPDX-License-Identifier: Apache-2.0
"""Use the archived split link and edge tiles to exercise the all-net reader."""
import json
from pathlib import Path

import pytest

from rc1 import all_guides as scan

DIR = Path(__file__).resolve().parent/"rc1"
XS = [7200*i for i in range(239)]+[1724160]
YS = [7200*i for i in range(98)]+[710640]
LAYER = {1:"HORIZONTAL",2:"VERTICAL",3:"HORIZONTAL",4:"VERTICAL"}


def test_the_measured_failure_and_both_vias():
    target = json.loads((DIR/"stopped-net.json").read_bytes())
    graph = json.loads((DIR/"stopped-readback.json").read_bytes())["graph"]
    rows = [(*g["layers"],tuple(g["box"])) for g in target["guides"]]
    aliases = {p["instance"]+"/"+p["pin"]:p["shapes"] for p in target["contacts"]}
    assert not scan.uncovered(aliases,rows)
    groups,count = scan.components(rows,XS,YS,LAYER)
    assert len(groups)==139 and count==2
    for lo,hi,*box in graph["remove"]:
        rows.remove((lo,hi,tuple(box)))
    add = [(lo,hi,tuple(box)) for lo,hi,*box in graph["add"]]
    assert scan.components(rows+add,XS,YS,LAYER)[1]==1
    for i in range(len(add)):
        assert scan.components(rows+add[:i]+add[i+1:],XS,YS,LAYER)[1]>1
    assert scan.uncovered(aliases,[r for r in rows if r[0]!=1])==sorted(aliases)


def test_a_wide_last_grid_cell_is_one_cell():
    box = (XS[-2],YS[-2],XS[-1],YS[-1])
    nodes,n = scan.components([(2,3,box)],XS,YS,LAYER)
    assert n==1 and set(nodes)=={(238,97,2),(238,97,3)}
    with pytest.raises(ValueError):
        scan.components([(2,3,(0,0,XS[-1]+1,1))],XS,YS,LAYER)
