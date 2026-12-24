# SPDX-License-Identifier: Apache-2.0
"""Verify group sizes, fixed terminals, pin counts and identical solver inputs."""
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re

import pytest

from routing import balance,partition,place_read

HERE=Path(__file__).parent/"routing"


def load(name):
    return json.loads((HERE/("e1-49-"+name+".json")).read_bytes())


def test_original_imbalance_and_new_assignment():
    raw=gzip.decompress((HERE/"e1-49-bands.part.gz").read_bytes())
    doc=load("bands")
    assert doc["answer"]==sha256(raw).hexdigest()
    assert doc["input_def"]==partition.BEFORE==load("initial-banks")["base"]["before"]["def"]
    assert doc["input_lef"]==partition.CELLS
    assert doc["cells"]==len(raw.splitlines())==31552
    assert Counter(map(int,raw.splitlines()))==dict(enumerate([3672,2990,3566,4480,4699,4332,3422,4391]))
    old=doc["balance"]
    assert sum(old["moved"].values())==635
    assert len(old["before"])==len(doc["sites"])==8
    assert sum(old["before"])==sum(doc["sites"])==266137
    assert max(abs(8*n-266137) for n in old["before"])>0.1*266137
    assert max(abs(8*n-266137) for n in doc["sites"])<=0.08*266137
    assert old["after"]==doc["sites"]
    assert max(old["cuts"])==948 and max(doc["cuts"])==1058
    assert doc["cuts"][::2]==old["cuts"][::2]
    assert doc["order"]==old["order"]
    assert all(doc["x"][a]<doc["x"][b] for a,b in zip(doc["order"],doc["order"][1:]))


def test_crossing_is_closed_first():
    # Four sites must move from left to right to fit an eight percent limit.
    cells={str(i):1 for i in range(100)}
    labels=[0]*58+[1]*42
    # Terminals 55 to 58 are the only ones connected across the cut.
    edges=[(i,i+4) for i in range(55,59)]+[(0,i) for i in range(1,55)]
    before=labels.copy()
    final,report=balance.balance(cells,edges,labels,[0,1])
    assert labels==before
    assert final==[0]*54+[1]*46
    assert report==dict(before=[58,42],after=[54,46],moved={"0 to 1":4})
    final,report=balance.balance(cells,edges,[1-x for x in labels],[1,0])
    assert final==[1]*54+[0]*46


def test_must_be_movable():
    with pytest.raises(ValueError):
        balance.balance({"0":100,"1":19},[(0,1,2)],[1,0],[0,1])
    with pytest.raises(ValueError):
        balance.balance({"0":4,"1":5,"2":7,"3":55},[(0,1)],[1,2,3,0],[0,1,2,3])


def test_signal_placement():
    trial=load("signal-m1")
    base=load("place-base")
    assert all(base[k]==trial[k] for k in ("version","src","requested","previous","grid","pdk"))
    assert trial["placement"]["odb_sha256"]!=base["placement"]["odb_sha256"]
    assert trial["counts"]==place_read.totals(trial["placement"],load("ndr-none-cuts"))
    assert trial["counts"]["peak"]==1422 and trial["counts"]["excess"]==14275
    def command(key,a):
        log=gzip.decompress((HERE/f"e1-49-{key}.log.gz").read_bytes())
        assert sha256(log).hexdigest()==a["log_sha256"]
        cmd,=re.findall(rb"^\+ global_placement .+$",log,re.M)
        return cmd
    assert command("signal-m1",trial)==command("place-base",base)
