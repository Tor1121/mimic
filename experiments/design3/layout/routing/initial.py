# SPDX-License-Identifier: Apache-2.0
"""Which E1 nets enter the first solve, and where did the four banks land?"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re


def latch(sm,word,bit):
    return (f"u_core.g_sm[{sm}].g_word[{word}].u_word.g_bit[{bit}]"
            ".genblk1.g_latch.u_latch")


def nets(text):
    """Read the unrouted, unbuffered DEF. Reject any non-pin clauses."""
    block,=re.findall(r"^NETS (.*?)^END NETS$",text,re.M|re.S)
    declared,*rows=block.replace("\\","").strip().split("\n    - ")
    big={}
    names=set()
    buses={f"u_core.g_sm[0].g_word[0].u_word.d[{b}]":b for b in range(16)}
    for row in rows:
        key,tail=row.split(None,1)
        if key in names or not re.fullmatch(r"(?:\( \S+ \S+ \)\s+)+\+ USE SIGNAL ;",tail.strip()):
            raise ValueError("Unexpected initial net "+key)
        names.add(key)
        pins=re.findall(r"\( (\S+) (\S+) \)",tail)
        if key in buses:
            expected={(latch(i,w,buses[key]),"D") for i in range(4) for w in range(32)}
            if not expected.issubset(pins):
                raise ValueError("Missing instruction latch input on "+key)
        if len(pins)>=135:
            big[key]=len(pins)
    if declared!=f"{len(names)} ;" or len(names)!=31587:
        raise ValueError("Wrong count of initial nets")
    counters={f"u_core.g_sm[{i}].pc[0]" for i in range(4)}
    ignored={n:sorted(k for k,v in big.items() if v>=n) for n in (150,200,257)}
    if (set(ignored[257])!={"clk","rst_ni"} or
            set(ignored[200])-set(ignored[257])!=counters or
            set(ignored[150])-set(ignored[200])!=set(buses)):
        raise ValueError("Unexpected cutoff population")
    return dict(nets=len(names),pins=big,ignored=ignored)


def banks(text):
    if text.count("UNITS DISTANCE MICRONS 1000 ;")!=1:
        raise ValueError("Expected nanometres")
    positions={}
    for name,x,y in re.findall(r"^\s*- (\S+) sg13cmos5l_dlhrq_1 \+ PLACED \( (\d+) (\d+) \)",
                               text.replace("\\",""),re.M):
        if name in positions:
            raise ValueError("Duplicate latch")
        positions[name]=(int(x),int(y))
    result=[]
    for i in range(4):
        keys=[latch(i,w,b) for w in range(32) for b in range(16)]
        if not all(k in positions for k in keys):
            raise ValueError("Missing placed latch")
        xs,ys=zip(*(positions[k] for k in keys))
        result.append(dict(machine=i,count=len(xs),x_nm=[min(xs),max(xs)],y_nm=[min(ys),max(ys)]))
    return result


def read(step):
    before,after=[json.loads((step/("state_"+suffix+".json")).read_bytes()) for suffix in ("in","out")]
    def identify(state):
        return {key:sha256(Path(state[key]).read_bytes()).hexdigest() for key in ("odb","def")}
    inp=identify(before)
    return dict(before=inp,after=identify(after),initial=nets(Path(before["def"]).read_text()),
                banks=banks(Path(after["def"]).read_text()))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("placement",type=Path)
    print(json.dumps(read(parser.parse_args().placement),indent=2))
