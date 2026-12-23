# SPDX-License-Identifier: Apache-2.0
"""Separate actual layout changes from the hold repair's running counter."""
from collections import Counter
from decimal import Decimal
import gzip
from hashlib import sha256
import json
from pathlib import Path

import pytest

from routing import repair_cells as cells

ROOT = Path(__file__).parent/"routing"
BUF = "sg13cmos5l_buf_1"


def read(name):
    return json.loads(gzip.decompress((ROOT/f"e1-49-{name}.json.gz").read_bytes()))


@pytest.mark.parametrize("name,reported,delays,other,changes,added,growth",[
    ("ndr-none",2,287,13,26,2635,58),
    ("groups-floor",18,336,0,1,3024,4),
])
def test_assigned_area_change(name,reported,delays,other,changes,added,growth):
    before = read("global-antennas")[name]
    data = read(f"{name}-repair-cells")
    repair = json.loads((ROOT/f"e1-49-{name}-repair.json").read_bytes())
    raw = gzip.decompress((ROOT/f"e1-49-{name}-repair.log.gz").read_bytes())
    assert sha256(raw).hexdigest()==repair["log_sha256"]==data["log"]
    assert cells.counter(raw,reported)==reported
    assert data["reported_hold"]==reported
    for which,hashes in (("in",before["after"]),("out",repair["output_sha256"])):
        assert {k:data["step_sha256"][which][k] for k in hashes}==hashes
    assert data["profile"]==name and data["cell_lef"]==cells.CELLS
    assert data["input_diodes"]==before["diodes"]
    assert data["after"]-data["before"]==len(data["inserted"])==delays+other
    assert Counter(data["inserted"].values())==data["counts"]
    assert data["counts"].get(cells.HOLD,0)==delays
    assert len(data["resized"])==changes
    assert not data["resized"].keys() & data["inserted"].keys()
    widths = data["sites_by_master"]
    assert widths[cells.HOLD]==9
    assert sum(widths[k] for k in data["inserted"].values())==data["added_sites"]==added
    assert sum(widths[b]-widths[a] for a,b in data["resized"].values())==data["resized_sites"]==growth
    expected = Decimal("1.8144")*(added+growth)
    assert expected==Decimal(str(data["area_delta_um2"]))
    areas = data["design_areas_um2"]
    assert abs(areas["out"]-areas["in"]-expected)<=1


def test_one_strength_change_on_clock_inputs():
    report = read("ndr-none-repair-cells")
    assert report["counts"]=={cells.HOLD:287,BUF:13}
    flips = {k:v for k,v in report["resized"].items() if any("dfr" in m for m in v)}
    assert flips=={"_50698_":["sg13cmos5l_dfrbpq_1","sg13cmos5l_dfrbpq_2"]}


def test_silent_zero_must_also_be_zero_in_metrics():
    line = b"[INFO RSZ-0032] Inserted 7 hold buffers.\n"
    assert cells.counter(line,7)==7
    assert cells.counter(b"",0)==0
    for log,count in [(line+line,7),(line,0),(line,8),(b"",None),(b"",7),(b"",False)]:
        with pytest.raises(ValueError):
            cells.counter(log,count)


DEF = r"""COMPONENTS 3 ;
    - ANTENNA_1 sg13cmos5l_antennanp + PLACED ( 200 300 ) N ;
    - u_core.u_store.u_sram memory + FIXED ( 0 0 ) N ;
    - a\[2\] buffer + PLACED ( 100 100 ) FS ;
END COMPONENTS
"""
NL = r""" memory \u_core.u_store.u_sram  (.A_CLK(clk));
 buffer \a[2]  (.A(in), .X(out));
"""


def test_allow_only_antenna_cells_to_be_older_than_the_netlist():
    views = cells.components(DEF,NL,1)
    assert views=={"ANTENNA_1":cells.ANTENNA,cells.SRAM:"memory","a[2]":"buffer"}
    assert views==cells.components(DEF,NL+" sg13cmos5l_antennanp ANTENNA_1 (.A(n));",0)


@pytest.mark.parametrize("layout,circuit,missing", [
    (DEF,NL,0), (DEF,NL,2), (DEF.replace("antennanp","inv_1"),NL,1),
    (DEF,NL.replace("buffer","buffer2"),1), (DEF,NL+NL,1),
    (DEF.replace("ANTENNA_1","u_core.u_store.u_sram"),NL,1),
    (DEF.replace("COMPONENTS 3","COMPONENTS 4"),NL,1),
    (DEF,NL.splitlines()[0],2),
])
def test_reject_an_incomplete_account(layout,circuit,missing):
    with pytest.raises(ValueError):
        cells.components(layout,circuit,missing)


def test_compute_delta_from_widths_before_rounding():
    old = {cells.SRAM:"ram","x":"inv1"}
    new = {**old,"x":"inv2","hold1":cells.HOLD,"rebuffer1":BUF}
    widths = {"inv1":3,"inv2":4,BUF:4,cells.HOLD:9}
    result = cells.changes(old,new,widths)
    assert result["area_delta_um2"]==25.4016
    for wrong in ({"x":"inv2"},{cells.SRAM:"ram"},{**new,"hold2":BUF},{**new,"foo":cells.HOLD}):
        with pytest.raises(ValueError):
            cells.changes(old,wrong,widths)
