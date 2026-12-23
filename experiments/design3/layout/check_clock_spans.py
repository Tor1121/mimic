# SPDX-License-Identifier: Apache-2.0
"""E1 global clock guides on identical placements at 49%."""
import gzip
import json

import pytest

from routing import clock_spans as spans


def test_guide_differences_on_matched_nets():
    rows = spans.compare()
    expected = {
        "reduced": (57,[0,1540,1115,0],[0,1122,1103,686],15,13,29),
        "retained": (34,[0,256,149,2],[0,201,170,13],5,27,2),
        "other": (507,[0,4630,4783,971],[0,4712,4833,1177],129,205,173),
        "total": (598,[0,6426,6047,973],[0,6035,6106,1876],149,245,204),
    }
    for key,(n,d,o,short,equal,long) in expected.items():
        assert rows[key]==dict(nets=n,default=d,ordinary=o,shorter=short,equal=equal,longer=long)
        assert short+equal+long==n
    assert rows["memory"]==dict(net="delaynet_8_clk",assigned=False,nets=1,
                                default=[0,2,8,0],ordinary=[0,2,8,0],shorter=0,equal=1,longer=0)
    guides = []
    for name in spans.PROFILES:
        file = spans.HERE / f"e1-49-{name}-clock-guides.json.gz"
        guides.append(json.loads(gzip.decompress(file.read_bytes()))["clocks"])
    def same(name):
        return sorted(guides[0][name].splitlines())==sorted(guides[1][name].splitlines())
    assert not same(rows["memory"]["net"])
    assert sum(same(name) for name in guides[0])==121
    for row,x in zip(guides,(165600,151200)):
        assert f"{x} 345600 {x+7200} 360000 Metal2\n" in row[rows["memory"]["net"]]


VALID = b"a\\[2\\]\n(\n0 0 7200 14400 Metal2\n)\n"


def test_box_extraction_retains_escapes():
    assert spans.extract(VALID,{"a\\[2\\]":1})==({"a\\[2\\]":"0 0 7200 14400 Metal2\n"},1)


@pytest.mark.parametrize("raw", [VALID[:-2], VALID+VALID, VALID.replace(b"(\n",b"()\n"),
                                  VALID.replace(b"2\\]",b"3\\]"), b"a\\[2\\]\n(\n)\n"])
def test_reject_bad_records(raw):
    with pytest.raises(ValueError):
        spans.extract(raw,{"a\\[2\\]":1})


@pytest.mark.parametrize("box", ["", "0 0 0 14400 Metal2", "0 0 14400 14400 Metal2",
                                 "0 0 7200 14400 Metal1", "0 0 7200 14400 Metal5",
                                 "0 0 7200 21600 Metal2"])
def test_reject_wrong_spans(box):
    d = dict(clocks={"a":{"first":0}}, guides={"CLOCK":dict(nets=1,Metal2_boxes=1,
             Metal2_y=1,Metal2_nets=1)})
    assert spans.count({"a":"0 0 7200 14400 Metal2\n"},d)=={"a":(0,1,0,0)}
    with pytest.raises(ValueError):
        spans.count({"a":box+"\n"},d)


def test_ordinary_repaired_clock_guides():
    net = "clknet_leaf_8_clk_regs"
    assert spans.resized("ndr-none")==dict(nets=598,before=14017,after=14353,
            spans_equal=304,layers_equal=283,boxes_equal=158,different_sinks=[net])
    path = spans.HERE / "e1-49-ndr-none-resized-clocks.json.gz"
    d = json.loads(gzip.decompress(path.read_bytes()))
    a = spans.report("ndr-none")[1][net]["inputs"]
    b = d["database"]["clocks"][net]["inputs"]
    assert a=={"sg13cmos5l_dfrbpq_1/CLK":12,"sg13cmos5l_inv_1/A":1}
    assert b==a|{"sg13cmos5l_dfrbpq_1/CLK":11,"sg13cmos5l_dfrbpq_2/CLK":1}
