# SPDX-License-Identifier: Apache-2.0
"""Assemble two endpoints and connect only their digital pins between edges."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from struct import pack
import subprocess
from tempfile import TemporaryDirectory

from mimic.asm import assemble
from mimic.host import Host, SMConfig
from mimic.store import MimicStore
from mimic import regs as R

HERE = Path(__file__).resolve().parent
IDLE = 1 << 8  # host chip-select high, lower eight pins driven by the peer or tied low


def force(bit):
    src = (HERE/"force.pio").read_text()
    assert 0 <= bit <= 7
    if bit:
        src = src.replace("    nop side 0 [3]",
                          f"    set x, {bit-1} side 0\nagain:\n    jmp x-- again side 0 [13]\n    nop side 0 [2]")
    return src


def compile_program(source, tool=None):
    obj, = assemble(source).values()
    if tool:
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"probe.pio"
            path.write_text(source)
            raw = subprocess.check_output([tool,"-o","hex",str(path)],text=True)
            assert [int(s,16) for s in raw.split()] == list(obj.instructions)
    return obj


class Board:
    def __init__(self, source, word, mode, bit, tool):
        self.chip = MimicStore()
        self.tape = bytearray()
        self.scan = []
        self.words = []
        host = Host(self)
        host.pio_compat(outputs=mode=="sticky")
        for sm, src, tx in [(0,source,word),(1,force(bit),3)]:
            program = compile_program(src,tool)
            assert program.sideset_size - int(program.sideset_opt) <= 2 and not program.sideset_pindirs
            self.words.append(list(program.instructions))
            host.load_program(program.instructions+[0]*(32-len(program.instructions)),sm)
            cfg = SMConfig.for_program(program)
            cfg.set_in_pins(0).set_jmp_pin(0).set_set_pins(8,1).set_out_pins(8,1)
            cfg.set_sideset_pins(10 if sm else 9)
            if sm:
                cfg.set_out_special(True,True,1)
            host.sm_init(sm,cfg)
            if tx is not None:
                host.put(sm,tx)
            else:
                for _ in range(3):
                    self.tick()
        mask = 1 if mode == "off" else 3
        self.tick(bus=("w",R.CTRL,mask|mask<<8))
        self.load = len(self.tape)//16
        assert self.load == 280, self.load
        assert self.outputs == 0

    def tick(self,pins=IDLE,bus=None):
        value = self.chip.step(pins,bus)
        flags, addr, data = 0, 0, 0
        if bus:
            addr = bus[1]
            flags, data = (2,bus[2]) if bus[0]=="w" else (12,value)
        self.tape.extend(pack("<HHBBIHB3x",pins,0,flags,addr,data & 0xffffffff,
                              self.chip.pads_out,self.chip.pads_oe))
        assert not self.chip.pads_oe
        return value

    def write(self,addr,data):
        self.tick(bus=("w",addr,data))
        self.tick()
        self.tick()

    @property
    def outputs(self):
        return self.chip.pads_out >> 8 & 7

    def edge(self,peer,poll):
        addr = R.sm_reg(0,R.SM_ADDR)
        pc = self.tick(IDLE|peer, ("r",addr) if poll else None)
        self.scan.append((self.outputs,pc))

    def stop(self,peer):
        self.tick(IDLE|peer,("w",R.CTRL,0))
        def read(addr):
            return self.tick(IDLE|peer,("r",addr))
        level = read(R.FLEVEL)
        result = dict(level=level,debug=read(R.FDEBUG),irq=read(R.IRQ),pc=read(0x23),
                      x=read(0x29),y=read(0x2a),rx=[read(0x27) for _ in range(level>>4 & 15)])
        return result


def run(a,b,word,mode,bit,cycles,poll,tool=None,reply=None):
    left = Board(a,word,mode,bit,tool)
    right = Board(b,reply,"off",0,tool)
    for _ in range(cycles):
        x,y = left.outputs,right.outputs
        left.edge(y,poll)
        right.edge(x,poll)
    x,y = left.outputs,right.outputs
    status = [left.stop(y),right.stop(x)]
    return (left,right),status


def check(a,b,word,mode,bit,cycles,tool,simulators):
    quiet,result = run(a,b,word,mode,bit,cycles,False,tool)
    poll,again = run(a,b,word,mode,bit,cycles,True)
    assert result == again
    received = word | (1 << bit if mode=="sticky" else 0)
    assert result[1]["rx"] == [received << 24] and result[0]["rx"] == [(255-received) << 24], result
    clocks = 0
    for left,right in zip(quiet,poll):
        assert [x[0] for x in left.scan] == [x[0] for x in right.scan]
        for board in (left,right):
            n = len(board.tape)//16
            clocks += n
            for simulator in simulators:
                test = subprocess.run([simulator],input=board.tape,capture_output=True,check=False)
                assert test.returncode == 0 and test.stdout == f"{n} clocks identical\n".encode(), test.stdout
    return dict(input=word,mode=mode,bit=bit,received=received,reply=255-received,status=result,
                clocks=clocks,load=quiet[0].load,quiet=[sha256(x.tape).hexdigest() for x in quiet],
                read=[sha256(x.tape).hexdigest() for x in poll])


if __name__ == "__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("--tool",help="Also check all words with pioasm")
    p.add_argument("--sim",action="append",default=[])
    p.add_argument("--all",action="store_true")
    p.add_argument("--save",type=Path)
    args=p.parse_args()
    assert __debug__
    programs = [(HERE/f).read_text() for f in ("send.pio","answer.pio")]
    examples = [(0xa6,m,0) for m in ("off","legacy","sticky")]
    if args.all:
        examples += [(0,"sticky",i) for i in range(8)]
        examples += [(255,"sticky",7),(1,"legacy",3),(0x42,"off",4)]
    reports=[]
    for w,m,i in examples:
        row=check(*programs,w,m,i,256,args.tool,args.sim)
        print(f"{m:6} bit {i}  {w:02x} → {row['received']:02x} → {row['reply']:02x}",row["clocks"],flush=True)
        reports.append(row)
    if args.save:
        with args.save.open("x") as stream:
            print(json.dumps(reports,indent=2),file=stream)
