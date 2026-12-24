# SPDX-License-Identifier: Apache-2.0
"""Independent bounds for the observed pin projections and the ideal track count."""
from itertools import combinations, product
import json
from pathlib import Path
from shutil import copyfile

import pytest

from routing import cuts,metal3


def test_strict_opposite_sides():
    xs = list(range(9))
    boxes = list(combinations(range(8),2))
    nets = list(product(boxes, repeat=3))
    # The direct definition checks all pairs and permits no touches.
    expected = [sum(any(b[1]<x for b in net) and any(b[0]>x for b in net)
                    for net in nets) for x in xs]
    assert cuts.demand(xs,nets) == expected
    assert cuts.demand(xs,[[(1,2),(2,5),(4,6),(6,7)]]) == [0,0,0,1,1,1,0,0,0]


def test_fixed_shapes():
    a,b = metal3.projections()
    for point,peak,n,clock in ((a,568800,1502,22),(b,612000,1522,23)):
        index = point["x"].index(peak)
        assert (point["total"][index],point["clocks"][index]) == (n,clock)
        assert point["at"] == [peak]
        assert point["ideal"][0]["cuts_over"] == 127
        assert point["ideal"][0]["tracks"] == 84*11+13*12+20
        assert point["ideal"][-1]["tracks"] == 1691
        assert all(sum(v>r["tracks"] for v in point["total"])==r["cuts_over"]
                   for r in point["ideal"])
    assert a["clocks"]==b["clocks"]


@pytest.mark.parametrize("xs,nets", [([],[]),([1,1],[]),([1],[[(2,3)]]),
                                     ([1],[[(0,1),(2,2)]]),([2,1],[])])
def test_bad_geometry(xs,nets):
    with pytest.raises(ValueError):
        cuts.demand(xs,nets)


@pytest.mark.parametrize("amount", [-1,100,101])
def test_bad_budget(amount):
    with pytest.raises(ValueError):
        cuts.budget([17],amount)


@pytest.mark.parametrize("kind", ["source","pins","nets","counts","columns","summary","repair"])
def test_mixed_inputs_rejected(tmp_path,kind):
    p = Path(__file__).with_name("routing")
    for name in ("ndr-none","ndr-none-cuts","resized-cuts","ndr-none-guides","ndr-none-repair"):
        f=p/f"e1-49-{name}.json"
        copyfile(f,tmp_path/f.name)
    target = tmp_path/("e1-49-ndr-none-guides.json" if kind=="repair" else "e1-49-resized-cuts.json")
    record=json.loads(target.read_bytes())
    if kind=="source": record["odb_sha256"]="0"*64
    if kind=="pins": record["ignored"].append("clk")
    if kind=="nets": record["nets"]["SIGNAL"]+=1
    if kind=="counts": record["crossings"]["SIGNAL"][3]=-1
    if kind=="columns": record["x"].pop()
    if kind=="summary": record["ideal"][2]["cuts_over"]+=1
    if kind=="repair": record["log_sha256"]="7"*64
    target.write_text(json.dumps(record))
    with pytest.raises(ValueError):
        metal3.projections(tmp_path)
