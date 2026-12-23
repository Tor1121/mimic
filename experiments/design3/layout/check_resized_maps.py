# SPDX-License-Identifier: Apache-2.0
"""Compare the two Metal3 readings against the measured route inputs."""
from base64 import b64decode
import gzip
import json
from pathlib import Path
import shutil

import pytest

from routing import metal3,place_read

HERE=Path(__file__).parent/"routing"
STEM="e1-49-ndr-none"


def test_same_metal3_cells():
    start=next(row for row in metal3.records() if row["id"]=="ndr-none")
    end,=metal3.resized([start])
    a,b=[b64decode(r["excess"]) for r in (start,end)]
    assert len(a)==len(b)==239*98
    assert (start["m3"],end["m3"],end["total"])==(31341,32151,33084)
    assert (sum(b),sum(x>0 for x in b),max(b))==(32149,10768,15)
    assert (sum(x>=8 for x in b),sum(x>=10 for x in b))==(91,32)
    assert sum(x>=8 and y>=8 for x,y in zip(a,b,strict=True))==5


@pytest.mark.parametrize("bad",["log","database","capacity","layer","width","first"])
def test_reject_different_input(tmp_path,bad):
    for suffix in ["-repair.json","-repair.log.gz","-metal3.json.gz","-resized-metal3.json.gz"]:
        shutil.copyfile(HERE/(STEM+suffix),tmp_path/(STEM+suffix))
    start=next(row for row in metal3.records() if row["id"]=="ndr-none")
    log=tmp_path/(STEM+"-repair.json")
    grid=tmp_path/(STEM+"-resized-metal3.json.gz")
    a=json.loads(log.read_bytes())
    b=json.loads(gzip.decompress(grid.read_bytes()))
    if bad=="log":
        a["log_sha256"]="0"*64
    if bad=="database":
        b["odb"]=start["database"]
    if bad=="capacity":
        b["capacity"][0][0]+=1
    if bad=="layer":
        a["completed"][-1]["layers"]["Metal3"]["overflow"]-=1
    if bad=="width":
        b["usage"][0].pop()
    if bad=="first":
        start["database"]="0"*64
    log.write_text(json.dumps(a))
    grid.write_bytes(gzip.compress(json.dumps(b).encode()))
    with pytest.raises(ValueError):
        metal3.resized([start],tmp_path)


def test_global_placement_reference():
    data=json.loads((HERE/"e1-49-cut-history.json").read_bytes())["positions"]["globalplacement"]
    frame=json.loads((HERE/(STEM+"-cuts.json")).read_bytes())
    expected=dict(peak=1417,peak_x=[568800],above=103,excess=15036,total=215125)
    assert place_read.totals(data,frame)==expected
    data["crossings"]["SIGNAL"][frame["x"].index(568800)]-=1
    with pytest.raises(ValueError):
        place_read.totals(data,frame)
