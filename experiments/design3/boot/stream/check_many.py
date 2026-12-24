# SPDX-License-Identifier: Apache-2.0
"""Test the continuous reader against independently measured single groups."""
from gzip import decompress
import json
import pytest

from read_many import HERE, Side, U, check_input, check_usb, frames, sends

ROOT = HERE.parent/"clocks/evidence"


def group(report_a, report_b, lost=False):
    return {"reports":[report_a,report_b],"lost_ack":lost}


def test_fresh_payload_can_equal_previous():
    plan = [group("11","22"), group("22","33",True), group("33","44")]
    script,drop = frames(plan)
    assert len(script)==70 and script[drop]==("host","ACK",None)
    assert [n for side,kind,n in script if kind=="SOF"]==list(range(17,38))
    assert [(kind,data) for side,kind,data in script if kind.startswith("DATA")]==[
        ("DATA0","11"),("DATA1","22"),("DATA0","22"),("DATA0","22"),
        ("DATA1","33"),("DATA0","33"),("DATA1","44")]
    assert script[drop-1]==("device","DATA0","22")
    assert script[drop+3]==script[drop-1]


def test_no_second_erasure():
    with pytest.raises(ValueError,match="Multiple dropped"):
        frames([group("a","b",True),group("c","d",True)])


@pytest.mark.parametrize("name",["slower-5ns","faster"])
def test_single_group(name):
    saved = ROOT/name
    run = json.loads((saved/"run.json").read_bytes())
    receipt = json.loads((saved/"timing.json").read_bytes())
    def trace(k):
        return decompress((saved/(k+".gz")).read_bytes())
    h = Side("host",U,0,trace("host"))
    d = Side("device",U+run["offset"],run["phase"],trace("device"))
    origin = receipt["origin"]
    count,acks,peer,bounds = check_usb(h,d,[run],origin,96*run.get("delay_ps",0))
    assert count==receipt["packets"] and peer==receipt["peer"]
    assert bounds==receipt.get("local_gaps",receipt["turnaround_ticks"])
    assert check_input(h,d,origin,0,run)==receipt["receive"]
    for item,target in zip(sends(h,acks,[run]),receipt["send"],strict=True):
        assert item.pop("sof") in (20,22)
        item["tx"] = [x-origin for x in item["tx"]]
        assert item==target
    with pytest.raises(ValueError,match="Input phase"):
        check_input(h,d,origin,1,run)
    with pytest.raises(ValueError,match="Number of USB packets"):
        check_usb(h,d,[run,dict(run,lost_ack=False)],origin,0)
