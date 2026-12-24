# SPDX-License-Identifier: Apache-2.0
"""Independent fixtures for wire-level decoders. No chip simulator needed."""

import pytest
from chain import MODES, preload, read_upload, transactions, serial
from compare_chain import decoder, expected
from lessons import spi


def line(port, data, phase=0):
    return [1]*7 + [value*2 for value in spi(port,data,phase) for _ in range(3)] + [0]*390 + [1]*14


def frame(channel,data):
    levels=[15]*16
    for value in data:
        for bit in [0,*[(value>>i)&1 for i in range(8)],1]:
            levels += [15 ^ ((1-bit)<<channel)]*4
    return levels+[15]*8


@pytest.mark.parametrize("port",range(4))
@pytest.mark.parametrize("phase",[0,1])
def test_all_bytes(port,phase):
    for byte in range(256):
        data=[byte,255-byte,byte]
        packets=transactions(line(port,data,phase))
        request,=packets
        start,end,address,payload,partial=request
        assert start==7 and end==490 and address==0xa6+port*16 and not partial
        assert [v for t,v in payload]==data
        launch=payload[0][0]+7
        samples=frame(port,data)
        samples=[15]*(launch-16)+samples+[15]*(490-launch)
        events=serial(samples,packets)
        assert [tuple(r) for r in decoder(samples)]==events==[(launch+i*40,port,v) for i,v in enumerate(data)]


def test_frame_damage():
    levels=frame(3,[0x40,0x20,0x10])
    for t in range(16,136):
        bad=levels.copy()
        bad[t]^=8
        with pytest.raises(ValueError):
            decoder(bad)
    assert decoder([15]*10)==[]


def test_wire_damage():
    good=line(0,[9])
    for j in (6,7,8,13,14,15,16,17,18,19,20):
        wrong=good.copy()
        wrong[j]^=2
        with pytest.raises(ValueError):
            transactions(wrong)
    with pytest.raises(ValueError,match="incomplete playback"):
        transactions(good[:100])
    with pytest.raises(ValueError,match="outside select"):
        transactions(good+[5])


def test_jumper_or_lost_clock():
    good=line(2,[9])
    bad=good.copy()
    start=7+3*17
    for j in range(start,start+6):
        bad[j]^=4
    assert transactions(bad)[0][3][0][1]==25
    bad=good.copy()
    for j in range(7+3*20,7+3*21):
        bad[j]^=2
    assert transactions(bad)[0][-2:]==([],1)


def test_uploaded_words():
    program=[(16,0x7134),(27,0x98ff0175),(16,0x9705)]
    seq=preload(program)
    assert read_upload(seq)==program
    for bad in (seq[:52],seq[:98]+[1]+seq[99:]):
        with pytest.raises(ValueError):
            read_upload(bad)


def test_controls():
    rows={}
    for mode in MODES:
        sequence=list(expected(mode))
        assert len(sequence)==18
        rows[mode]=[b for k,lane,send,received in sequence for b in received]
    assert [len(rows[t]) for t in MODES]==[33,35,33,33,30,33]
    clean=rows["clean"]
    assert sum(a!=b for a,b in zip(clean,rows["jumper"],strict=True))==1
    assert sum(a!=b for a,b in zip(clean,rows["lesson"],strict=True))==3
