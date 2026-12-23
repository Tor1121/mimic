# SPDX-License-Identifier: Apache-2.0
"""Hold both clock schedules, both payloads and all SPI traffic fixed. Erase one ACK."""
from argparse import ArgumentParser
from gzip import decompress
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"clocks"))
from cable import samples  # noqa: E402
from review import review  # noqa: E402
from timing import U, require  # noqa: E402


def read(p):
    return json.loads(p.read_bytes())


def compare(old,new):
    require(old["lost_ack"]!=new["lost_ack"] and
            all(type(x["lost_ack"]) is bool for x in (old,new)),"Need one ACK loss")
    changed = {k for k in old.keys() | new.keys() if old.get(k)!=new.get(k)}
    require(changed=={"host","device","lost_ack"},"Changed clock, stimulus or setup")


def check_events(kept,lost):
    require(kept["packets"]==85 and lost["packets"]==86 and not kept["missing"] and
            len(lost["missing"])==2,"No additional retry")
    for key in ("origin","host","device","receive","send","service","first_input_margin"):
        require(kept[key]==lost[key],"Different "+key)
    require(len(kept["ack"])==2 and len(lost["ack"])==3,"ACK count")
    first,retry,last = lost["ack"]
    require(first==kept["ack"][0] and first["report"]==retry["report"] and
            retry["packet"]==first["packet"]+4 and last["packet"]==retry["packet"]+4 and
            last==dict(kept["ack"][1],packet=kept["ack"][1]["packet"]+1),"ACK order or timing")
    zero = kept["origin"]
    hidden = [(2*(zero+first[k])-1)*U for k in ("start","end")]
    require(lost["missing"]==hidden,"Wrong ACK suppressed")
    return first,retry


def pair(name, extra):
    original = HERE.parent/"clocks/evidence"/name
    for p in (original,extra):
        review(p)
    old = read(original/("run.json" if name.endswith("5ns") else "repeat.json"))
    new = read(extra/"run.json")
    compare(old,new)
    def data(key):
        return tuple(decompress((p/(key+".gz")).read_bytes()) for p in (original,extra))
    a,b = data("access.json")
    require(a==b,"Changed SPI commands or readback")
    before,after = (original,extra) if not old["lost_ack"] else (extra,original)
    kept,lost = (read(p/"timing.json") for p in (before,after))
    first,retry = check_events(kept,lost)
    changes = {}
    for side in ("host","device"):
        x,y = data(side)
        changes[side] = samples(x,y,side)
        require(x[1::6]==y[1::6],"Dedicated outputs changed")
        first_byte = next(i for i,(v,w) in enumerate(zip(x,y,strict=True)) if v!=w)
        k,col = divmod(first_byte,6)
        require(col in (4,5),"First change is not a USB sample")
        changes[side].update(first_clock=k,first_edge="fall" if col==4 else "rise")
        if side=="host":
            require(k>kept["origin"]+(12+21)*48000+12,"Host saw change before the retry poll")
        else:
            t = new["phase"]+(2*k+col-4)*(U+new["offset"])
            crossing = (2*(kept["origin"]+first["k"])-1)*U + 96*new["delay_ps"]
            require(0<t-crossing<=U+new["offset"],"Unexpected first changed sample")
    return dict(period_ppm=new["offset"],delay_ps=new["delay_ps"],changes=changes,
                source=sha256(a).hexdigest(),packets=[kept["packets"],lost["packets"]],
                extra_ack=retry,unchanged_output=kept["send"])


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("name",choices=("slower","slower-5ns","faster","faster-5ns"))
    p.add_argument("--extra",type=Path)
    a = p.parse_args()
    print(json.dumps(pair(a.name,a.extra or HERE/"evidence"/a.name),indent=2))
