# SPDX-License-Identifier: Apache-2.0
"""Buffer trees at a cut, including pin touches and clock loads."""
import pytest

from routing import branches as b, metal3


def shape(label,left,right):
    # A drives two independent buffers. Their outputs each drive a chip pin.
    cells={c:("sg13cmos5l_buf_1",0,0) for c in ("a","b")}
    def pin(c,p,d,x):
        return (c,p,d,x,x+1)
    nets={"source":(label,[pin(None,"i","OUTPUT",0)]+
                    [pin(c,"A","INPUT",left) for c in cells])}
    for c in cells:
        nets[c]=(label,[pin(c,"X","OUTPUT",right),pin(None,c,"INPUT",10)])
    return cells,nets


@pytest.mark.parametrize("kind",["SIGNAL","CLOCK"])
@pytest.mark.parametrize("left,right,physical,repeat,inside",[
    (1,2,2,1,0),(8,9,1,0,0),(4,5,0,0,1),(7,3,3,2,0)])
def test_branches(kind,left,right,physical,repeat,inside):
    cells,nets=shape(kind,left,right)
    result,counts=b.crossings(cells,nets,[5])
    row=result[kind]
    assert counts=={kind:2}
    assert row["endpoints"]==[1] and row["local"]==[0]
    assert row["physical"]==[physical] and row["repeat"]==[repeat] and row["inside"]==[inside]


def test_detour():
    cells,nets=shape("SIGNAL",8,9)
    for k in cells:
        nets[k][1][1]=(None,k,"INPUT",2,3)
    row=b.crossings(cells,nets,[5])[0]["SIGNAL"]
    assert row["local"]==row["physical"]==[3]
    assert row["endpoints"]==row["repeat"]==[0]


@pytest.mark.parametrize("problem",["driver","loop","empty","load","class","out","shape"])
def test_bad_tree(problem):
    cells,nets=shape("SIGNAL",1,8)
    if problem=="driver":
        nets["a"][1].append(nets["source"][1][0])
    elif problem=="loop":
        nets["a"][1].append(nets["source"][1].pop(1))
    elif problem=="empty":
        nets["b"][1].pop()
        nets["a"][1].pop()
    elif problem=="load":
        del nets["b"]
    elif problem=="class":
        nets["a"]=("CLOCK",nets["a"][1])
    elif problem=="out":
        nets["b"][1][0]=("b","Q","OUTPUT",2,4)
    elif problem=="shape":
        nets["a"][1][1]=(None,"o","INPUT",1,1)
    with pytest.raises(ValueError):
        b.crossings(cells,nets,[5])


def test_clock_load_without_output():
    cells,nets=shape("CLOCK",1,2)
    cells["clkload7"]=("sg13cmos5l_buf_8",0,0)
    nets["a"][1][1]=("clkload7","A","INPUT",9,10)
    row=b.crossings(cells,nets,[5])[0]["CLOCK"]
    assert row["endpoints"]==[1] and row["physical"]==[2]


def test_real_trees():
    for stage,name,expected in zip(metal3.projections(),("ndr-none","resized"),
                                  ((1318,186,3,5,135),(1325,194,10,7,107)),strict=True):
        report=metal3.load(metal3.HERE/f"e1-49-{name}-branches.json")
        db=metal3.load(metal3.HERE/f"e1-49-{name}-cuts.json")["odb_sha256"]
        r=metal3.branch_stats(stage,report,db)
        j=stage["total"].index(stage["peak"])
        assert tuple(r[k][j] for k in ("endpoints","repeat","local","inside","register_q"))==expected
        assert r["pc_q"][j]==r["instruction_q"][j]==0
        assert r["physical"]==stage["total"]
        assert all(1459680<=x<=1714080 for bank in report["bank_x_dbu"] for x in bank)
        assert min(x for x,n in zip(stage["x"],r["instruction_q"]) if n)==1461600
        with pytest.raises(ValueError):
            metal3.branch_stats(stage,report,"wrong")
        report["counts"]["SIGNAL"]["inside"][j]+=1
        with pytest.raises(ValueError):
            metal3.branch_stats(stage,report,db)
