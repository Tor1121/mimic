"""Observe what two unchanged hosts actually read on damaged traffic, phase zero."""
import importlib.util
from pathlib import Path
import sys

here = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(here),str(here.parents[1]/'sw')]
import chip
from mimic.sim import Sim

def probe(n,changes):
    loader = importlib.util.spec_from_file_location('candidate',here/'programs'/str(n)/'candidate.py')
    candidate = importlib.util.module_from_spec(loader)
    loader.loader.exec_module(candidate)
    last_change = {}
    old = 0
    for at,mask in changes:
        for bit in range(4):
            if (mask ^ old) >> bit & 1:
                assert at-last_change.get(bit,0)>=250
                last_change[bit]=at
        old=mask
    samples = iter(changes)
    at,mask = next(samples)
    level = k = 0
    def pads():
        nonlocal at,mask,k,level
        if not powered:
            return 15
        time = k*125//6
        k+=1
        if time > changes[-1][0]+6000:
            raise chip.Over
        if time>=at:
            level=mask
            at,mask=next(samples,(10**9,0))
        return level^15
    powered=False
    sim=Sim(pads=pads,spi=True,clk_per_bit=8,write_clk_per_bit=6)
    for name in ('xfer','xfer_write','xfer_nibble'):
        def slow(tx,send=getattr(sim.bus,'_'+name,None) or getattr(sim.spi,name)):
            rx=send(tx)
            sim.model_bus.idle(chip.THINK)
            return rx
        setattr(sim.bus,'_xfer' if name=='xfer' else name,slow)
    desk=chip.Desk(sim)
    candidate.setup(desk)
    words=[]
    get=desk.host.get
    def capture(m):
        result=get(m)
        words.append((m,result))
        return result
    desk.host.get=capture
    flags=[]
    flag=desk.flag
    def read_pad(pad):
        v=flag(pad)
        if pad==14:
            flags.append((flag(15),flag(12)+2*flag(13)+4*v))
        return v
    desk.flag=read_pad
    powered=True
    try:
        candidate.serve(desk)
    except chip.Over:
        pass
    if n==49:
        print(n,changes,'(P15,P14:12)',flags,flush=True)
        return flags
    print(n,changes,' '.join(f'RX{m}={w:04x}' for m,w in words),flush=True)
    return [w for m,w in words]

if __name__=='__main__':
    prefix=[(20000,1),(25200,0),(25850,1),(28450,2),(31050,1),(31700,0),
            (32350,1),(33650,2),(34000,0),(34300,1)]
    for extra in [[],[(34342,3)]]:
        probe(21,prefix+extra+[(36250,0)])
    for width in [2100,3000,3300,3600]:
        probe(54,[(22000,1),(25600,0),(26200,7),(26680,12),(28180,15),
                  (28180+width,2),(29080+width,11),(30280+width,15),(32380+width,0)])

    for width in [2100,3000,3300,3600]:
        probe(49,[(22000,1),(25600,0),(26200,3),(27100,10),(27400,3),(27700,15),
                  (27700+width,7),(28180+width,12),(29680+width,15),(31780+width,0)])
