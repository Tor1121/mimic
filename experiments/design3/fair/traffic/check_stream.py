# SPDX-License-Identifier: Apache-2.0
"""Negative controls on an already captured, unedited package run."""
from argparse import ArgumentParser
from pathlib import Path

from bus import check, decode, expect, review, stream


def fails(why,fn,*args):
    try:
        fn(*args)
    except ValueError as e:
        expect(str(e).startswith(why),str(e))
        return
    raise AssertionError("escaped corruption: "+why)


def controls(archive):
    mode="aligned"
    r=review(archive)
    raw=(archive/"aligned.trace").read_bytes()
    cmd=(archive/"aligned.hex").read_bytes()
    data,origin,_,writes=stream(mode)
    def flip(t,b):
        off=t*17
        x=int(raw[off:off+6],16)^b
        return raw[:off]+f"{x:06x}".encode()+raw[off+6:]
    t=origin+writes[211][0]+3
    marker=origin+r[mode]["responses"][4][1]+1
    expect(int(raw[marker*17:marker*17+6],16)&(1<<14),"expected marker")
    fails("marker",check,mode,flip(marker,1<<14),cmd)
    fails("output",check,mode,flip(t,1),cmd)
    fails("output",check,mode,flip(t,16),cmd)
    fails("output",check,mode,flip(t,32),cmd)
    fails("pin directions",check,mode,flip(t,1<<16),cmd)
    fails("length",check,mode,raw[17:],cmd)
    fails("wrong input",check,mode,raw,cmd[9:])
    first=next(i for i in range(origin+14,len(data)) if data[i]&512)
    data[first-2]^=1024
    fails("short clock",decode,data,origin,mode)
    data[first-2]^=1024
    for i in range(first-3,first+3):
        data[i]^=1024
    fails("wrong command",decode,data,origin,mode)
    print("Five complete runs, nine detected faults")


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    args=parser.parse_args()
    controls(args.archive)
