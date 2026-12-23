# SPDX-License-Identifier: Apache-2.0
"""Re-read the complete published captures without an external decoder."""
from functools import lru_cache
import json

import pytest

from observed import CORE, EVIDENCE, HELLO, PERIOD, SAMPLES, check_fields, core, fields, package, reading, require_model
from read_pins import inspect, sources, strobe
from read_wire import parse


@pytest.mark.parametrize("key",SAMPLES)
def test_core(key):
    wave,data = core(key)
    item = data["received"]
    changed = key.endswith("-bad")
    original = int(key.split("-")[0])
    assert data["changed"]==changed and data["model"]==original
    assert data["words"]==[18,23,22]
    expected = f"{original:02x}0000"+"000440"*4+"00"
    assert data["source"]==expected
    assert item["body"]==("fedcba9876543210"*2 if changed else data["source"])
    assert len(wave)==224048
    rows = fields((CORE/(key+".txt")).read_bytes())
    headers = check_fields(rows,item)
    assert headers==(["Header error"] if original==62 else [])
    if changed:
        ref = core(str(original))[1]
        assert item["check"]==ref["received"]["check"] and not item["valid"]
        assert reading(rows)==254
        with pytest.raises(ValueError,match="Model ID 254 differs"):
            require_model(rows,original)
    else:
        require_model(rows,original)
    assert data["clocks"]==226142


def test_all_replayed():
    observed = (CORE/"checked.tsv").read_text().splitlines()
    assert observed==[f"check_send.py::test_frame[{model}-{changed}]\t1\t226142\tidentical"
                      for model in HELLO for changed in (False,True)]


@lru_cache(maxsize=2)
def board(mode):
    return package(mode)


@pytest.mark.parametrize("mode",["clean","changed"])
def test_package(mode):
    pulse,plan,report = board(mode)
    annotations = (EVIDENCE/mode/"native.txt").read_bytes()
    assert report["cycles"]==1508236 and report["accesses"]==648
    assert report["disconnected"]==211468 and report["first_input"]==212236
    assert [row["first"] for row in report["frames"]]==[2258]*3
    assert [row["check"] for row in report["frames"]]==["bca9","2578","bddf"]
    assert len(pulse)==PERIOD*3 and plan["changed"]==(mode=="changed")
    for i,(model,frame) in enumerate(zip(HELLO,report["frames"],strict=True)):
        rows = fields(annotations,PERIOD*i,PERIOD*(i+1))
        headers = check_fields(rows,frame)
        assert headers==(["Header error"] if model==62 else ["Stop Header"])
        if mode=="changed":
            with pytest.raises(ValueError,match="Model ID 254 differs"):
                require_model(rows,model)
        else:
            require_model(rows,model)


def test_just_one_word():
    a,b = (board(name)[1] for name in ("clean","changed"))
    assert a["frames"]==b["frames"]
    changes = [(x,y) for x,y in zip(a["commands"],b["commands"],strict=True) if x!=y]
    assert changes==[([192012,"900440","f00000"],[192012,"904440","f00000"])]


def test_final_stuff_is_real():
    pulse,meta = core("62")
    assert meta["received"]["inserted"]==[15,153]
    # Remove the short pulse after the last five ones. The remaining
    # flag still looks like a flag but there is no final stuff bit.
    assert pulse[132032:132800]==b"\0"*384+b"\1"*384
    with pytest.raises(ValueError,match="missing last stuff"):
        parse(pulse[:132032]+pulse[132800:])
    with pytest.raises(ValueError,match="Low interval"):
        parse(pulse[:132416]+b"\0"+pulse[132417:])


def test_wrong_id_or_absent_decoder_cannot_count():
    with pytest.raises(ValueError,match="Expected one model"):
        require_model([],55)
    with pytest.raises(ValueError,match="Model ID 22"):
        require_model(fields((CORE/"22.txt").read_bytes()),55)
    with pytest.raises(ValueError,match="Expected one model"):
        require_model(fields((CORE/"55.txt").read_bytes())*2,55)


@pytest.mark.parametrize(("slot","bit","why"),[(0,1,"Port access"),(2,32,"Pad readback"),
                                               (4,1,"direction"),(2,16,"Strobe")])
def test_corrupt_bus(slot,bit,why):
    raw,description = sources(EVIDENCE/"clean")
    plan = json.loads(description)
    index = plan["start"]*5+slot
    with pytest.raises(ValueError,match=why):
        inspect(raw[:index]+bytes([raw[index]^bit])+raw[index+1:],plan)


def test_strobe_must_have_idle():
    raw,description = sources(EVIDENCE/"clean")
    first = json.loads(description)["start"]*5
    port = raw[first+2:first+5*PERIOD:5]
    with pytest.raises(ValueError,match="after message"):
        strobe(port[:-1]+b"\1")
