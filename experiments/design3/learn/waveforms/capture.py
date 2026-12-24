# SPDX-License-Identifier: Apache-2.0
"""Model the capture and replay on the actual machine configuration, then compare RTL."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from struct import pack
import subprocess

from mimic.store import MimicStore, StoreBus, StoreHost
from sample import IDLE, READY, SAMPLE, BEAT, install
from lessons import FIRST, ORDER, book, exercise


class Port(StoreBus):
    def __init__(self):
        self.pins=IDLE
        self.tape=bytearray()
        super().__init__(MimicStore(), lambda:self.pins|(self.model.pads_out & self.model.pads_oe))

    def _step(self,bus):
        seen=self.pins|(self.model.pads_out & self.model.pads_oe)
        reply=super()._step(bus)
        f,a,v=0,0,0
        if bus is not None:
            a=bus[1]
            f,v=(2,bus[2]) if bus[0]=="w" else (12,reply)
        self.tape.extend(pack("<HHBBIHB3x",seen,0,f,a,v & 0xffffffff,
                              self.model.pads_out,self.model.pads_oe))
        return reply


def trial(width,divider,seed,order,fair=True,workers=True):
    bus=Port()
    h=StoreHost(bus)
    install(h,divider,fair,workers,width)
    setup=len(bus.tape)//16
    assert set(bus.tape[4:16*setup:16])=={0,2}
    levels=exercise(book(seed,width),order)
    for level in levels:
        bus.pins=level
        bus.idle(1)
    stop=len(bus.tape)//16
    h.set_enabled(15,False)
    bus.idle(410)
    memory=h.store_read(32,480)
    data=bytes(bus.tape)
    return data,dict(width=width,divider=divider,seed=seed,order=list(order),
                     fair=fair,workers=workers,setup=setup,stop=stop,clocks=len(data)//16,
                     memory=memory,sha256=sha256(data).hexdigest())


def compare(data,exe):
    result=subprocess.run([exe],input=data,capture_output=True)
    assert result.returncode==0 and result.stdout==f"{len(data)//16} clocks identical\n".encode(), (
        exe,result.stdout,result.stderr)


def experiments():
    for width in (4,5):
        for div in (1,3):
            yield f"w{width}-d{div}",(width,div,119,ORDER)
    yield "priority",(5,3,119,ORDER[:3],False,True)
    yield "alone",(5,3,119,ORDER,False,False)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    p=ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    p.add_argument("--sim",action="append",default=[],type=Path)
    p.add_argument("--parent",action="append",default=[],type=Path)
    args=p.parse_args()
    args.out.mkdir()
    for name,params in experiments():
        tape,info=trial(*params)
        (args.out/(name+".bin")).write_bytes(tape)
        (args.out/(name+".json")).write_text(json.dumps(info,indent=2)+"\n")
        for sim in args.sim+([] if info["fair"] else args.parent):
            compare(tape,sim)
        print(name,info["setup"],info["stop"],info["clocks"],info["sha256"],flush=True)
