# SPDX-License-Identifier: Apache-2.0
"""Keep the two packages and both clocks running between choices of data."""
from argparse import ArgumentParser
from gzip import compress
from hashlib import sha256
import json
from pathlib import Path
from subprocess import PIPE, Popen
import sys

HERE = Path(__file__).resolve().parent
CLOCKS = HERE.parent/"clocks"
sys.path.insert(0,str(CLOCKS))

from run import Clocks, HALF, inputs, relay, require  # noqa: E402


def window(pair, folder, base, index, reports, lose):
    """Advance from the end of one USB frame group into the next without a reset."""
    period = HALF+base["offset"]
    def falling(t):
        return (t*2*HALF - base["phase"] + 2*period-1)//(2*period)
    zero = base["host_idle"]-10
    first = zero+(29+7*index)*48000+12
    stimuli, end = inputs(first,48000,reports)
    start = pair.device
    n = falling(end)-start
    rx = bytearray(2*n)
    slots = []
    for time, data in stimuli.items():
        k = falling(time)
        offset = 2*(k-start)
        samples = bytes(data)
        require(0 <= offset <= len(rx)-6000 and len(samples)==6000,"New input window")
        rx[offset:offset+6000] = samples
        slots.append(k)
    (folder/"rx.bin").write_bytes(rx)
    require(pair.ask(("f " if lose else "n ")+str(n),n)=="-","Streaming input")
    record = dict(slots=slots,armed=start,lost_ack=lose,host_cycles=pair.now,
                  device_cycles=pair.device,gpio6=sha256(rx).hexdigest(),
                  reports=[r.hex() for r in reports])
    print("Group",index+1,"complete",pair.now,pair.device,flush=True)
    return record


def run(binary, folder, choose, offset, phase, delay, loss, groups):
    require(__debug__ and 1<=groups<=10 and 0<=loss<=groups,"Invalid schedule")
    folder.mkdir()
    cmd = [binary,folder,str(offset),str(phase),str(delay)]
    following = []
    with Popen(cmd, stdin=PIPE, stdout=PIPE, text=True) as proc:
        pair = Clocks(proc)
        try:
            base = relay(pair,folder,lambda:choose(0),offset,phase,loss==1)
            count = len(pair.commands)
            print("Group 1 complete",pair.now,pair.device,flush=True)
            for i in range(1,groups):
                reports = choose(i)
                require(len(reports)==2 and all(len(b)==8 for b in reports),"Report lengths")
                following.append(window(pair,folder,base,i,reports,i+1==loss))
            require(len(pair.commands)==count,"Extra SPI access")
        finally:
            proc.stdin.close()
            code = proc.wait()
            rows = (json.dumps(pair.commands,indent=1)+"\n").encode()
            (folder/"access.json.gz").write_bytes(compress(rows,mtime=0))
        require(code==0,"Simulator exit")
    extra = dict(following=following,runner=sha256(Path(__file__).read_bytes()).hexdigest())
    for name, final in (("host",pair.now),("device",pair.device)):
        raw = (folder/(name+".bin")).read_bytes()
        require(len(raw)==final*6,"Incomplete output")
        cut = 6*base[name+"_cycles"]
        for prefix,data,meta in (("",raw[:cut],base), ("extra-",raw[cut:],extra)):
            meta[name] = sha256(data).hexdigest()
            (folder/(prefix+name+".gz")).write_bytes(compress(data,compresslevel=6,mtime=0))
    base.update(binary=sha256(binary.read_bytes()).hexdigest(),source=sha256((CLOCKS/"clocks.cpp").read_bytes()).hexdigest(),
                delay_ps=delay,accesses=count)
    for name,item in (("run",base),("continuation",extra)):
        (folder/(name+".json")).write_text(json.dumps(item,indent=2)+"\n")


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("sim",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--offset",type=int,required=True)
    p.add_argument("--phase",type=int,required=True)
    p.add_argument("--delay-ps",type=int,required=True)
    p.add_argument("--lose-in",type=int,default=0,help="Group number starting at 1, 0 for no loss")
    p.add_argument("--groups",type=int,default=3)
    p.add_argument("--reports",nargs="+",type=bytes.fromhex)
    a = p.parse_args()
    if a.reports:
        require(len(a.reports)==2*a.groups,"Two reports per group")
    def choose(i):
        return (a.reports[2*i:2*i+2] if a.reports else
                [bytes.fromhex(input(f"Group {i+1}, report {n+1}: ")) for n in range(2)])
    run(a.sim.resolve(),a.out,choose,a.offset,a.phase,a.delay_ps,a.lose_in,a.groups)
