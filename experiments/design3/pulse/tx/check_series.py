# SPDX-License-Identifier: Apache-2.0
"""Read all 63 IDs from one cold start. Compare independent pin and decoder records."""
from collections import Counter

import pytest

from observed import EVIDENCE, PERIOD, check_fields, fields, package


def test_whole_series():
    stream, plan, receipt = package("series")
    records = receipt["frames"]
    assert plan["sweep"] and not plan["changed"]
    assert receipt["accesses"]==648 and receipt["disconnected"]==211468
    assert receipt["first_input"]==212236
    assert len(stream)==63*PERIOD and receipt["cycles"]==27428236
    assert [r["model"] for r in records]==list(range(1,64))
    assert all(r["valid"] and r["first"]==2258 for r in records)
    assert sum(r["pulses"] for r in records)==10165
    assert sum(len(r["inserted"]) for r in records)==85
    assert Counter(len(r["inserted"]) for r in records)=={0:20,1:16,2:19,3:5,4:2,8:1}
    assert [len(set(channel)) for channel in zip(*(r["channels"] for r in records),strict=True)] == [
        63,63,63,62,63,33,63,62]
    assert max((r["end"],r["model"]) for r in records)==(169682,2)
    assert min((r["end"],r["model"]) for r in records)==(146642,38)
    native = (EVIDENCE/"series/native.txt").read_bytes()
    mismatches, different = [],Counter()
    # Assign annotations by the first sample of each pulse. Report a flag
    # error separately even if all the decoded data fields agree.
    slots = [[] for _ in records]
    for a,b,k,v in fields(native):
        slot,offset=divmod(a,PERIOD)
        assert 0<=slot<len(records) and a<=b<len(stream)
        slots[slot].append((offset,b-slot*PERIOD,k,v))
    for item,rows in zip(records,slots,strict=True):
        # pxx1.cpp:131-133 puts the first channel's low byte on the
        # wire unaltered. pd.py:231 labels it with its nibbles reversed.
        body=bytes.fromhex(item["body"])
        expected=[]
        for i in range(3,15,3):
            lo,middle,hi=body[i:i+3]
            expected.extend([lo | (middle&15)<<8, hi<<4 | middle>>4])
        assert expected==item["channels"]
        with pytest.raises(ValueError,match="^Different channels$"):
            check_fields(rows,item)
        labels=[n if j%2 else (n&0xf00) | (n&15)<<4 | (n>>4)&15
                for j,n in enumerate(expected)]
        different.update(j+1 for j,(a,b) in enumerate(zip(labels,expected,strict=True)) if a!=b)
        status = check_fields(rows,dict(item,channels=labels))
        byte_row="".join(v for _,_,k,v in rows if k==0).lower()
        flag="3f" if item["model"] in (28,63) else "7e"
        assert byte_row=="7e"+item["body"]+item["check"]+flag
        if status==["Header error"]:
            mismatches.append((item["model"],item["check"]))
        else:
            assert status==["Stop Header"]
    assert mismatches==[(28,"269f"),(63,"e79f")]
    assert different=={1:57,3:58,5:58,7:60}
