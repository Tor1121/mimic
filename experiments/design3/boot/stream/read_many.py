# SPDX-License-Identifier: Apache-2.0
"""Check each packet, the complete USB pair and quiet SPI across a continuation."""
from argparse import ArgumentParser
from gzip import decompress
from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"clocks"))
from review import review  # noqa: E402
from timing import (Side, U, expected, intervals, network, packet, receive, require, wire)  # noqa: E402


def frames(plan):
    script = []
    masks = []
    for i,row in enumerate(plan):
        first = expected(row["reports"], row["lost_ack"])[62:]
        for who,kind,value in first:
            if kind=="ACK" and row["lost_ack"] and not any(k==i for k,_ in masks):
                masks.append((i,len(script)))
            script.append((who,kind,value+7*i if kind=="SOF" else value))
    require(len(masks)<=1,"Multiple dropped ACKs in this trial")
    return script,masks[0][1] if masks else None


def check_usb(host,device,plan,zero,flight):
    groups = sorted(host.groups()+device.groups(), key=lambda g:g[0])
    want,drop = frames(plan)
    # Include the control replies in the turnaround limits, just like the
    # single-group reader. The long reset itself is the first drive.
    require(len(groups)==63+len(want),"Number of USB packets")
    prefix = expected(plan[0]["reports"],plan[0]["lost_ack"])[:62]
    _,previous,_,_,sender = groups[0]
    missing = None
    acks, turns, poll = [], [], None
    for i, ((start,stop,a,b,side), fields) in enumerate(zip(groups[1:],prefix+want,strict=True),-62):
        raw = packet(a,b,side,i<0)
        require((side.name,raw["name"],raw["value"])==fields,
                f"USB packet {i+62} observed {raw}, expected {fields}")
        t = side.drive(raw["k"])
        gap = t-previous+8*sender.half
        require(start>=previous and gap>=16*U+(flight if side!=sender else 0),"Short USB gap")
        if side==device or fields[1]=="ACK":
            require(side!=sender and gap+flight<=60*U,"Long USB gap")
            turns.append(gap)
        if fields[1]=="SOF":
            poll = fields[2]
            require(raw["k"]==zero+(12+poll)*48000+12,"SOF drift")
        if i>=0 and fields[1]=="ACK":
            acks.append(dict(k=raw["k"],end=b,sof=poll,report=want[i-1][2],hidden=i==drop))
        if i==drop:
            require(fields[1]=="ACK","Unexpected fault")
            missing = (start,stop)
        previous,sender = stop,side
    require(len(acks)==2*len(plan)+int(drop is not None),"Report count")
    peer = dict(host=wire(groups,host,flight=flight),device=wire(groups,device,missing,flight))
    return len(groups)-1, acks, peer, [min(turns)-flight,max(turns)+flight]


def check_input(host,device,zero,index,row):
    start = row["armed"]
    h,d = row["host_cycles"], row["device_cycles"]
    require(host.drive(h)<=device.drive(d)<host.drive(h+1),"Clock endpoint")
    first = zero+(29+7*index)*48000+12
    expected = (first-200,first+96000-200,first+240000-12000,first+288000+6600)
    require(row["slots"][0]>start,"Input started too soon")
    for ref,k in zip(expected,[*row["slots"],d],strict=True):
        require(device.fall(k-1)<ref*2*U<=device.fall(k),"Input phase")
    rd,mid = device.rd[start:d],device.mid[start:d]
    levels = receive(rd,mid,start,row["slots"])
    require([v["carried"] for v in levels[1:]]==row["reports"],"Report mismatch")
    mask = bytes(v&64 for v in range(256))
    data = bytearray(2*(d-start))
    data[::2],data[1::2] = mid.translate(mask),rd.translate(mask)
    require(sha256(data).hexdigest()==row["gpio6"],"GPIO6 hash")
    return levels


def sends(host,acks,plan):
    fresh = [a for a in acks if (a["sof"]-17)%7!=4]
    require(len(fresh)==2*len(plan),"Unexpected new packet count")
    levels = host.data.translate(bytes(v>>4&3 for v in range(256)))
    result = []
    for ack,(a,b) in zip(fresh,intervals(host.oe,48),strict=True):
        frame = network(levels,a,b,bytes.fromhex(ack["report"]))
        require(frame.startswith("0200000000020200000000010800") and ack["k"]<a<ack["end"]<b,
                "Ethernet content or timing")
        result.append(dict(sof=ack["sof"],report=ack["report"],tx=[a,b],fcs=frame[-8:],
                           overlap=ack["end"]-a,visible=ack["end"]-a-5))
    return result


def inspect(folder, extra):
    require(__debug__,"Assertions required")
    review(folder)
    base = json.loads((folder/"run.json").read_bytes())
    tail = json.loads((extra/"continuation.json").read_bytes())
    require(sha256((HERE/"run_many.py").read_bytes()).hexdigest()==tail["runner"],"Wrong source")
    plan = [base,*tail["following"]]
    require(len(plan)>1 and all(type(row["lost_ack"]) is bool for row in plan),"Group count or choice")
    for previous,now in zip(plan,plan[1:]):
        require(previous["device_cycles"]==now["armed"],"Skipped clocks")
    chips,hashes = [],{}
    for name in ("host","device"):
        end = decompress((extra/("extra-"+name+".gz")).read_bytes())
        require(sha256(end).hexdigest()==tail[name] and set(end[::6])=={1},"Changed pins or extra SPI")
        raw = decompress((folder/(name+".gz")).read_bytes())+end
        require(len(raw)==6*plan[-1][name+"_cycles"],"Short run")
        hashes[name] = sha256(raw).hexdigest()
        chips.append(Side(name,U,0,raw) if name=="host" else Side(name,U+base["offset"],base["phase"],raw))
    host,device = chips
    zero = base["host_idle"]-10
    count,acks,peer,turns = check_usb(host,device,plan,zero,96*base["delay_ps"])
    incoming = [check_input(host,device,zero,i,row) for i,row in enumerate(plan)]
    tx = sends(host,acks,plan)
    return dict(hashes=hashes,packets=count,host=host.n,device=device.n,groups=len(plan),
                incoming=incoming,acks=acks,send=tx,peer=peer,turnaround_ticks=turns)


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path,help="Checked initial capture")
    p.add_argument("--extra",type=Path,help="Unpacked continuation to add after checking")
    a = p.parse_args()
    data = inspect(a.folder,a.extra or a.folder)
    result = a.folder/"continuous.json"
    if a.extra:
        for name in ("extra-device.gz","extra-host.gz","continuation.json"):
            dest = a.folder/name
            require(not dest.exists(),"Already archived")
            copyfile(a.extra/name,dest)
            require((a.extra/name).read_bytes()==dest.read_bytes(),"Copy error")
        with result.open("x") as fp:
            print(json.dumps(data,indent=2),file=fp)
    require(json.loads(result.read_bytes())==data,"Review differs")
    print(json.dumps({k:v for k,v in data.items() if k not in ("peer","incoming","acks")},indent=2))
