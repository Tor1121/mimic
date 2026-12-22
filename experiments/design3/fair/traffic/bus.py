# SPDX-License-Identifier: Apache-2.0
"""Send 512 bytes through one machine while the other three load pages."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from mimic import regs as R
from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.store import StoreHost

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"learn/waveforms"))
from chain import RUN, Upload, preload, read_upload
from observe import expect

SIZE=512
IMAGE=assemble((HERE/"bus.pio").read_text())
MODES=("idle","priority","aligned","jitter","gaps")
KEY=128


def upload(fair):
    wire=Upload()
    host=StoreHost(wire)
    wire.write(R.SYSCFG,4)  # quad data writes, SCK filter on
    host.page_fair(fair)
    host.store_page(1,IMAGE["worker"])
    host.store_page(2,IMAGE["responder"])
    for i in range(4):
        name=("worker","worker","responder","nibbles")[i]
        code=IMAGE[name]
        cfg=SMConfig.for_program(code)
        if i<3:
            cfg.set_set_pins(27,5).set_out_pins(12+i,1)
            cfg._field("extctrl",R.EXTCTRL_PAGES_LSB,1,1)
        else:
            cfg.set_out_pins(0,6).set_sideset_pins(4).set_host_width(8)
            cfg.set_out_shift(True,False,32)
        host.load_program(code,i)
        host.sm_init(i,cfg,initial_pc=2 if i==2 else 0)
    for word in IMAGE["directions"].instructions:
        host.sm_exec(3,word)
    host.enable_in_sync(15)
    return wire.operations


def stream(mode):
    ops=upload(mode!="priority")
    commands=preload(ops)
    expect(read_upload(commands)==ops,"serial boot")
    setup=[256]*96+[RUN|256]*32+[RUN|(p<<8) for p in commands]
    # As in chain.py the enable strobe leaves 14 clocks in the upload.
    origin=len(setup)-14
    after=[RUN|256]*73
    start=len(after)+14
    source=bytes((85+157*i if i<256 else 18+243*i)&255 for i in range(SIZE))
    def bit(n,extra=0):
        word=RUN|(n<<10)
        after.extend([word]*(3+extra)+[word|512]*3)
        return len(after)+14-3
    writes=[]
    if mode!="idle":
        after.extend([RUN]*12)
        for i in reversed(range(8)):
            bit((0xd6>>i)&1)
        for i,b in enumerate(source):
            stretch=0
            if mode=="jitter":
                stretch=1
            elif mode=="gaps" and i%19==0:
                stretch=6
            bit(b>>4,stretch)
            rise=bit(b&15)
            writes.append((rise+4,b))
        after.extend([RUN]*10)
    after.extend([RUN|256]*max(480,6310-len(after)))
    for j in range(12):
        when=start+300+j*481
        for k in range(8):
            after[when+k-14]|=KEY
    data=setup+after
    return data,origin,ops,writes


def schedule(size,requests,conflicts,fair):
    marking=bytearray(size)
    marking[0]=3
    ask={0:2,1:2}
    pending=set()
    end=-1
    running=None
    groups=[]
    waiting=None
    counted=0
    for now in range(size):
        for sm in (0,1):
            if now==ask[sm]:
                pending.add(sm)
        if now in requests and waiting is None:
            pending.add(2)
            waiting=now
        if running is not None and now!=end:
            continue
        prior=running
        if prior is not None:
            if now+1<size:
                marking[now+1] |= 1<<prior
            if prior==2:
                groups.append([waiting,now])
                waiting=None
            else:
                ask[prior]=now+3
        running=None
        if pending:
            offset=prior+1 if fair and prior is not None else 0
            running=min(pending,key=lambda k:(k-offset)%4)
            pending.remove(running)
            due=now+2
            for n in range(33):
                while due in conflicts:
                    counted+=1
                    due+=1
                due+=3 if n<32 else 1
            end=due
    return marking,groups,counted


def decode(data,origin,mode):
    """Recover the command, payload and synchronized write times from wires."""
    prefix=[v>>8&255 for v in data[128:origin+14]]
    ops=read_upload(prefix)
    port=[v>>8&255 for v in data[origin:]]
    selected=[t for t,v in enumerate(port[14:],14) if not v&1]
    if mode=="idle":
        expect(not selected,"host not idle")
        return ops,[]
    expect(selected and len(selected)==selected[-1]-selected[0]+1,"burst select")
    edges=[(i,x>>2) for i,x in enumerate(port) if i>14 and x&2 and not port[i-1]&2]
    expect(len(edges)==8+2*SIZE,"burst edge count")
    prev=selected[0]-1
    for i,(t,value) in enumerate(edges):
        expect(value<(2 if i<8 else 16),"bad pin")
        expect(t-prev>=6 and all(port[t+k]==(value<<2 | (2 if k>=0 else 0))
                                 for k in range(-3,3)),"short clock or unstable data")
        prev=t
    command=sum(value<<(7-j) for j,(t,value) in enumerate(edges[:8]))
    expect(command==0x80|0x56,"wrong command")
    writes=[(t+4,hi*16+lo) for (_,hi),(t,lo) in zip(edges[8::2],edges[9::2],strict=True)]
    return ops,writes


def check(mode,raw,hexfile):
    data,origin,ops,writes=stream(mode)
    pins=[int(v,16) for v in hexfile.splitlines()]
    expect(pins==data,"wrong input")
    actual,events=decode(pins,origin,mode)
    expect(actual==ops and writes==events,"serial decode")
    writes=events
    traces=raw.splitlines()
    expect(len(traces)==len(data)+1 and traces[-1]==f"DONE {len(data)}".encode(),"length")
    expect(all(len(s)==16 and s[6:]==(b" 00 000000" if i<98 else b" 00 000800") for i,s in enumerate(traces[:-1])),"unexpected second chip")
    levels=[int(line[:6],16) for line in traces[origin:-1]]
    n=len(levels)
    expect(all(v>>16==63 for v in levels),"pin directions")
    requests=[i+3 for i in range(1,n) if data[origin+i]&KEY and not data[origin+i-1]&KEY]
    expect(len(requests)==12 and len({t%12 for t in requests})==12,"request phases")
    ideal,responses,slips=schedule(n,requests,{t for t,b in writes},mode!="priority")
    for t,x in enumerate(levels):
        expect(x>>12&15==ideal[t],f"marker {t}, saw {x>>12&15} expected {ideal[t]}")
    expect(len(responses)==(0 if mode=="priority" else 12),"lost request")
    want=[0]*n
    value=0
    pos=0
    for at,b in writes:
        for j in range(pos,at+2):
            want[j]=value
        lo,hi=b&15,b>>4
        want[at+2:at+9]=[32+lo,48+lo,48+lo,32+lo,hi,16+hi,16+hi]
        value=hi
        pos=at+9
    for j in range(pos,n):
        want[j]=value
    for t,x in enumerate(levels):
        expect(x&255==want[t],f"output {t}, saw {x&255} expected {want[t]}")
    sampled=[x&47 for i,x in enumerate(levels) if i and x&16 and not levels[i-1]&16]
    expect(len(sampled)==len(writes)*2 and all((u&32) and not v&32 for u,v in zip(sampled[::2],sampled[1::2])),"nibble clock")
    got=bytes((lo&15)+16*hi for lo,hi in zip(sampled[::2],sampled[1::2]))
    expect(got==bytes(b for t,b in writes),"wrong bytes")
    wire=bytes(x&63 for x in levels)
    return dict(clocks=len(data),boot=len(ops),count=len(got),unique=len(set(got)),
                stimulus=sha256(hexfile).hexdigest(),
                requests=requests,responses=responses,wait=[b-a for a,b in responses],
                slots_lost=slips,periods=sorted({t%3 for t,b in writes}),
                wire=sha256(wire).hexdigest(),payload=sha256(got).hexdigest(),
                marker=sha256(ideal).hexdigest(),output=sha256(raw).hexdigest())


def run(sim,root):
    root.mkdir()
    for m in MODES:
        data,_,_,_=stream(m)
        cmd="".join(f"{w:08x}\n" for w in data).encode()
        (root/(m+".hex")).write_bytes(cmd)
        res=subprocess.run([sim],input=cmd,capture_output=True,check=True)
        (root/(m+".trace")).write_bytes(res.stdout)


def review(root):
    r={m:check(m,(root/(m+".trace")).read_bytes(),(root/(m+".hex")).read_bytes())
       for m in MODES}
    expect(r["idle"]["slots_lost"]==0 and r["idle"]["count"]==0,"idle")
    for m in MODES[1:]:
        expect((r[m]["count"],r[m]["unique"])==(SIZE,256),"coverage")
        expect(r[m]["payload"]==r["aligned"]["payload"],"data")
        expect(r[m]["requests"]==r["idle"]["requests"],"different requests")
    expect(r["priority"]["wire"]==r["aligned"]["wire"],"stream perturbed")
    for m in ("aligned","gaps"):
        expect(len(r[m]["periods"])==1 and r[m]["slots_lost"]==1,"alignment")
        expect(r[m]["responses"]==r["aligned"]["responses"],"skipped slots")
    expect(r["jitter"]["periods"]==[0,1,2] and r["jitter"]["slots_lost"]>1,"offset")
    return r


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("--sim",type=Path)
    args=parser.parse_args()
    if args.sim:
        run(args.sim,args.root)
    result=review(args.root)
    print(json.dumps(result,indent=2))
