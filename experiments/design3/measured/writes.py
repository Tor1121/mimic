# SPDX-License-Identifier: Apache-2.0
"""Exercise every enable index with overlapping layers and with the direction extension."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from struct import Struct
import subprocess

from mimic import regs as R
from mimic.store import MimicStore

STEP = Struct("<HHBBIHBxxx")
STICKY, INLINE, SIDE, DIR = 1<<17, 1<<18, 1<<30, 1<<29
MODES = (0x03, 0x43)
LEVELS = R.DBG_PADOUT
DIRECTIONS = R.DBG_PADOE


def transform(word, op):
    if op & 2:
        word=int(f"{word:032b}"[::-1],2)
    return (word ^ 0xffffffff) if op & 1 else word


class Host:
    """Start from power-on state. No internal state is written by the test."""
    def __init__(self, mode):
        self.model = MimicStore()
        self.data = bytearray()
        self.reads = 0
        self.write(R.PIO_COMPAT,mode)
        self.check(R.PIO_COMPAT,mode)

    def tick(self, bus=None):
        data = self.model.step(0,bus)
        flags = address = value = 0
        if bus:
            address=bus[1]
            if bus[0]=="w":
                flags,value=2,bus[2]
            else:
                flags,value=12,data
                self.reads+=1
        self.data+=STEP.pack(0,0,flags,address,value,self.model.pads_out,self.model.pads_oe)
        return data

    def write(self, address, value):
        self.tick(("w",address,value))
        if R.is_sequenced(address):
            self.tick()
            self.tick()

    def reg(self, sm, off, value):
        self.write(R.sm_reg(sm,off),value)
        if off == R.SM_INSTR:
            self.tick()  # the issue clock

    def check(self, address, expected):
        value=self.tick(("r",address))
        assert value==expected, (len(self.data)//STEP.size,hex(address),hex(value),hex(expected))


def levels(mode):
    # SM0 continually supplies 0101. A transparent write by SM1 must
    # expose this value even if SM1 had the previous winning write.
    h=Host(mode)
    h.reg(0,R.SM_EXECCTRL,R.EXECCTRL_RESET|STICKY)
    h.reg(0,R.SM_PINCTRL,4<<26)
    h.reg(0,R.SM_INSTR,0xe005)
    # OUT four bits, optional side-set on bit 1 with one data bit.
    h.reg(1,R.SM_PINCTRL,(4<<20)|(2<<29)|(1<<10))
    oe=0
    cases=0
    for sel in range(32):
        for op in range(4):
            for enabled in (1,0):
                for side in (0,1):
                    cfg=R.EXECCTRL_RESET | STICKY | INLINE | SIDE | (sel<<19)
                    h.reg(1,R.SM_EXECCTRL,cfg)
                    val=(0x8215349a & ~(1<<sel)) | (enabled<<sel)
                    h.reg(1,R.SM_TXF,transform(val,op))
                    h.reg(1,R.SM_INSTR,0x80a0)
                    h.reg(1,R.SM_INSTR,0xb007 | (op<<3) | (side<<11))
                    want=val&15 if enabled or not mode&64 else 5
                    h.check(LEVELS,(want&13) | (side<<1))
                    h.check(LEVELS,want)
                    h.check(DIRECTIONS,oe)
                    # PINDIRS is independent of INLINE_OUT_EN. Even a
                    # suppressed MOV PINS must not suppress MOV PINDIRS.
                    h.reg(1,R.SM_EXECCTRL,cfg | DIR)
                    h.reg(1,R.SM_INSTR,0xb067 | (op<<3) | (side<<11))
                    oe=val&15
                    h.check(DIRECTIONS,(oe&13)|(side<<1))
                    h.check(DIRECTIONS,oe)
                    h.check(LEVELS,5)
                    cases+=1
    return h,cases


def queue(mode):
    h=Host(mode)
    cases=0
    for peek in (False,True):
        h.reg(1,R.SM_EXTCTRL,int(peek)<<31)
        for idx in range(32):
            # Blocking pull. The original A1 extension copies without
            # popping, while an ordinary pull consumes exactly one word.
            word=0xe195ab00 | (int(peek)<<5) | idx
            h.reg(1,R.SM_INSTR,0xa0e3)  # MOV OSR, NULL
            h.reg(1,R.SM_TXF,word)
            h.reg(1,R.SM_INSTR,0x80a0 | idx)
            ordinary = not idx or bool(mode&64 and not peek)
            copy = ordinary or (peek and idx==1)
            h.check(R.sm_reg(1,R.SM_DBG_OSR),word if copy else 0)
            h.check(R.FLEVEL,0 if ordinary else 0x100)
            if not ordinary:
                h.reg(1,R.SM_INSTR,0x80a0)
            h.reg(1,R.SM_INSTR,0xa0c7)  # MOV ISR, OSR
            h.reg(1,R.SM_INSTR,0x8020 | idx)
            h.check(R.FLEVEL,0x1000 if ordinary else 0)
            h.check(R.sm_reg(1,R.SM_DBG_ISR),0 if ordinary else word)
            if not ordinary:
                h.reg(1,R.SM_INSTR,0x8020)
            h.check(R.sm_reg(1,R.SM_RXF),word)
            h.check(R.FLEVEL,0)
            cases+=1
    return h,cases


def native(exe, data, fail=False):
    res=subprocess.run([str(exe.resolve())],input=data,capture_output=True,check=False)
    if not fail:
        assert res.returncode == 0 and not res.stderr
        assert res.stdout == f"{len(data)//16} clocks identical\n".encode(),res.stdout[:240]
    else:
        assert res.returncode == 1 and res.stdout, (res.returncode,res.stdout[:240],res.stderr[:240])


def exercise(e1,c2):
    summary={}
    for fn in (levels,queue):
        for mode in MODES:
            h,n=fn(mode)
            raw=bytes(h.data)
            native(e1,raw)
            # With the options off, the same tape also passes C2.
            # For the negative control change only the mode write and its
            # readback. Require C2 to disagree on a *program* result.
            clean=bytearray(raw)
            if mode&64:
                clean[6] &= 0xbf
                clean[16+6] &= 0xbf
            native(c2,clean,fail=bool(mode&64))
            native(e1,clean,fail=bool(mode&64))
            summary[f"{fn.__name__}-{mode:02x}"]=dict(cases=n,clocks=len(raw)//16,reads=h.reads,
                sha256=sha256(raw).hexdigest(),off_control="rejected" if mode&64 else "identical")
    return summary


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("Run with assertions")
    p=ArgumentParser(description=__doc__)
    p.add_argument("e1",type=Path)
    p.add_argument("c2",type=Path)
    args=p.parse_args()
    print(json.dumps(exercise(args.e1,args.c2),indent=2))
