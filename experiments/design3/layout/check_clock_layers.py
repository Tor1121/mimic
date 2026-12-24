# SPDX-License-Identifier: Apache-2.0
"""Compare all four settings and track a grouped clock tree through repair."""
import gzip
import json
import pytest

from routing import clock_spans as spans


@pytest.mark.parametrize("profile,totals,intervals,equal,shorter,longer",[
    ("original",[0,6426,6047,973],13446,598,0,0),
    ("ndr-none",[0,6035,6106,1876],14017,221,149,204),
    ("iters5",[0,6369,6049,993],13411,254,158,167),
    ("iters10",[0,6468,6065,769],13302,280,175,127),
])
def test_iterations_and_clock_cost(profile,totals,intervals,equal,shorter,longer):
    assert spans.by_layer(profile)==dict(nets=598,per_layer=totals,intervals=intervals,
                                         same_layers=equal,shorter=shorter,longer=longer)
    assert intervals==sum(totals)
    assert equal+shorter+longer<=598


@pytest.mark.parametrize("field",["src","pdk","requested","placed_sha256","nl","sdc","odb"])
def test_reject_another_input(tmp_path,field):
    for name in ("original","iters10"):
        path=spans.HERE/f"e1-49-{name}.json"
        obj=json.loads(path.read_bytes())
        if name=="iters10":
            target=obj if field in obj else obj["trials"][name]["input_sha256"]
            target[field]=None
        (tmp_path/path.name).write_text(json.dumps(obj))
    with pytest.raises(ValueError,match="Different (placement|router input)"):
        spans.by_layer("iters10",tmp_path)


def test_leaf_clock_spans_after_repair():
    p="groups-floor"
    assert spans.resized(p)==dict(nets=579,before=13834,after=13736,spans_equal=406,
                                  layers_equal=354,boxes_equal=264,different_sinks=[])
    before,pins,_=spans.report(p)
    data=json.loads(gzip.decompress((spans.HERE/f"e1-49-{p}-resized-clocks.json.gz").read_bytes()))
    after=spans.count(data["clocks"],data["database"])
    assert list(map(sum,zip(*before.values())))==[253,5682,5994,1905]
    assert list(map(sum,zip(*after.values())))==[264,5719,5968,1785]
    sram,=[n for n,x in pins.items() if any(k.endswith("/A_CLK") for k in x["inputs"])]
    assert before[sram]==after[sram]==(5,2,0,0)
    a,b=[{n for n,r in stage.items() if r[0]} for stage in (before,after)]
    assert (len(a),len(b),len(a&b))==(81,85,66)
    assert [sum(pins[n]["inputs"].get("sg13cmos5l_dfrbpq_1/CLK",0) for n in used)
            for used in (a,b)]==[740,756]
