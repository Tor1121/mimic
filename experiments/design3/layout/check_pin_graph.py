# SPDX-License-Identifier: Apache-2.0
"""Small placement cases and signal names that aggregate counts cannot check."""
import json
from pathlib import Path

import pytest

from pin_graph import LEFS,READER,TOP,match,placed,transform


def test_retained_short():
    trial=json.loads(Path(__file__).with_name("rc1-c2-40-pin-graph.json").read_bytes())
    assert trial["historical"] and trial["version"]=="3.1.0rc1"
    record=trial["physical"]
    assert record["reader_sha256"]==READER and record["lef_sha256"]==LEFS
    before,after=trial["original"],trial["negative"]
    assert record["sha256"]["gds"]!=after["gds_sha256"]
    assert record["extraction_sha256"]!=after["extraction_sha256"]
    assert record["connected_nets"]+record["isolated_buffer_outputs"]+1==record["extracted_nets"]
    assert record["extracted_nets"]==before["nets"]==after["nets"]+1
    assert record["ports"]==before["distinct_ports"]==after["distinct_ports"]+1
    assert not before["clock_and_reset_connected"] and after["clock_and_reset_connected"]
    assert after["netlist_result"]==f'ValueError: net count mismatch {after["nets"]} vs {before["nets"]}'
    assert after["def_result"]=="ValueError: Different physical connections on 2 nets"


@pytest.mark.parametrize("orient,expected",[
    ("N",(100,200,0,False)),("S",(820,3980,2,False)),
    ("FN",(820,200,2,True)),("FS",(100,3980,0,True))])
def test_origins(orient,expected):
    assert transform(100,200,orient,720,3780)==expected


@pytest.mark.parametrize("defect",["none","duplicated","missing","rotated","truncated","units","unknown"])
def test_layout(tmp_path,defect):
    source=tmp_path/"physical.def"
    text=(r"""UNITS DISTANCE MICRONS 1000 ;
COMPONENTS 3 ;
    - top.gate\[1\] m + PLACED ( 100 200 ) FS ;
    - top.gate\[2\] m + SOURCE TIMING + PLACED ( 900 200 ) FS ;
    - top.gate\[3\] m + SOURCE DIST + PLACED ( 1700 200 ) S ;
END COMPONENTS
""")
    for label,before,after in (("duplicated","900","100"),("missing","COMPONENTS 3","COMPONENTS 4"),
                               ("rotated"," FS "," E "),("truncated","END COMPONENTS\n",""),
                               ("units","1000 ;","100 ;"),("unknown","TIMING","OTHER")):
        if defect==label:
            text=text.replace(before,after)
    source.write_text(text)
    if defect=="none":
        assert placed(source,{"m":(720,3780)})=={
            ("m",100,3980,0,True):"top.gate[1]",("m",900,3980,0,True):"top.gate[2]",
            ("m",2420,3980,2,False):"top.gate[3]"}
    else:
        with pytest.raises(ValueError):
            placed(source,{"m":(720,3780)})


@pytest.mark.parametrize("problem",["none","short","swap","cell","pin","load","open","count","ena"])
def test_terminals(problem):
    clock="sg13cmos5l_buf_8"
    names=[(TOP,None),("b","one"),("b","two"),(clock,"clkload3")]
    cells=[(TOP,{"x":1,"y":2,"ena":0}),("b",{"A":1}),("b",{"B":2}),(clock,{"A":2,"X":3})]
    design={"a":{"x","one/A"},"b":{"y","two/B","clkload3/A"}}
    if problem=="none":
        assert match(names,cells,design)==dict(placed=3,ports=3,isolated_buffer_outputs=1,
                    extracted_nets=4,connected_nets=2,connected_pins=5)
        return
    if problem=="short":
        for _,pins in cells:
            pins.update({k:1 for k,v in pins.items() if v==2})
    elif problem=="swap":
        # Every cell type, net count and load count still agrees.
        names[1],names[2]=names[2],names[1]
    elif problem=="cell":
        cells[1]=("a",{"A":1})
    elif problem=="pin":
        cells[1]=("b",{"X":1})
    elif problem=="load":
        cells[3][1].pop("X")
    elif problem=="open":
        cells[3][1]["A"]=4
    elif problem=="count":
        cells.pop()
    elif problem=="ena":
        cells[0][1]["ena"]=1
    with pytest.raises(ValueError):
        match(names,cells,design)
