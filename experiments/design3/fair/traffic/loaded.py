# SPDX-License-Identifier: Apache-2.0
"""Four public marker pins during continuous SPI writes to a full FIFO."""
from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
IDLE = 256
TXF = 0x26


class Upload:
    def __init__(self):
        self.commands = []

    def write(self, address, data):
        self.commands.append((address,data))


def setup():
    from mimic import regs as R
    from mimic.asm import assemble_one
    from mimic.host import SMConfig
    from mimic.store import StoreHost

    stream = Upload()
    host = StoreHost(stream)
    stream.write(R.SYSCFG,0x14)  # disable spike filter, four data lines
    host.page_fair()
    page = assemble_one(""" .program marker
        mov pins, !null
        mov pins, null
        wait 0 gpio 0
        wait 1 gpio 0
        set pins, 0
    """)
    assert list(page.instructions)==[0xa00b,0xa003,0x2000,0x2080,0xe000]
    host.store_page(0,page)
    host.load_program(page.instructions[2:])
    for sm in range(4):
        cfg = SMConfig().set_out_pins(12+sm,1).set_set_pins(27,5)
        cfg.set_host_width(8)._field("extctrl",R.EXTCTRL_PAGES_LSB,1,1)
        host.sm_init(sm,cfg)
    host.enable_in_sync(15)
    return stream.commands


def completed(ask, conflicts):
    # The first issue is two clocks after acquisition. Each of the
    # following 31 words and the jump wants the bus three clocks later.
    finish = []
    for _ in range(4):
        due = ask+2
        for n in range(33):
            while due in conflicts:
                due += 1
            if n<32:
                due += 3
        ask = due+1
        finish.append(ask)
    return finish


class Wave:
    def __init__(self, upload):
        self.levels = [IDLE]*24
        self.writes = []
        self.queries = []
        for address,value in upload:
            self.levels += [0]*8
            self.byte(128|address)
            width = 2 if address==16 else 4
            for b in value.to_bytes(width,"little"):
                last = self.byte(b)
            wire_data = (value*65537 if width==2 else value)
            self.writes.append((last+(3 if len(self.writes) else 4),address,wire_data))
            self.levels += [0]*8 + [IDLE]*16
        self.levels += [IDLE]*32
        t = len(self.levels)
        self.levels.extend([IDLE]*550)
        self.trigger(t,0,0)

    def chunk(self, value, low, high):
        self.levels += [value<<10]*low
        rise = len(self.levels)
        self.levels += [(value<<10)|512]*high
        return rise

    def byte(self, value, low=3, high=3):
        for i in range(7,-1,-1):
            last = self.chunk((value>>i)&1,low,high)
        return last

    def trigger(self,t,period,phase):
        for i in range(t,t+8):
            self.levels[i] |= 1
        self.queries.append((t+3, period, phase))

    def burst(self, low, high):
        # No reads, CS stays low. Both half-cycles are >=2 for legal
        # writes. Use a separate 1+1 case for a digital stress test.
        period = 2*(low+high)
        gap = ((544+period-1)//period)*period
        self.levels.extend([0]*10)
        self.byte(TXF|128,low,high)
        begin = len(self.levels)
        for n in range(gap+16):
            datum = (n*115+65) & 255
            self.chunk(datum>>4,low,high)
            rise = self.chunk(datum&15,low,high)
            self.writes.append((rise+3,TXF,datum*0x01010101))
        for i in range(period):
            self.trigger(begin+period-high+4*period+i*(gap+1),period,i)
        self.levels += [0]*10+[IDLE]*32

    def check(self, trace, gates):
        records = [(int(t),int(port,16),int(v,16)) for t,port,v in
                   re.findall(r"^PIN (\d+) (\w+) (\w+)$",trace,re.M)]
        assert len(records)==len(self.levels)
        assert all(t==i and p==level for i,((t,p,_),level) in
                   enumerate(zip(records,self.levels,strict=True)))
        if not gates:
            got = [(int(t),int(a,16),int(d,16)) for t,a,d in
                   re.findall(r"^WRITE (\d+) (\w+) (\w+)$",trace,re.M)]
            if got != self.writes:
                for j,(a,b) in enumerate(zip(got,self.writes)):
                    if a!=b:
                        raise ValueError(f"write {j}, saw {a}, expected {b}")
                raise ValueError(f"write count {len(got)}, expected {len(self.writes)}")
        sample = bytes(v for _,_,v in records)
        want = bytearray(len(records))
        host = {t for t,a,d in self.writes if a==TXF}
        results = {}
        for ask,period,phase in self.queries:
            retired = completed(ask,host)
            for i,t in enumerate(retired):
                assert want[t+1]==0
                want[t+1] = 1<<i
            times = results.setdefault(str(period),[])
            assert phase==len(times)
            times.append(retired[-1]-ask)
        for i,(v,w) in enumerate(zip(sample,want,strict=True)):
            if v>>4 != w:
                raise ValueError(f"clock {i}, markers {v>>4:04b}, expected {w:04b}")
        assert results["0"]==[396] and max(results["8"])<=454 and max(results["4"])<=530
        return dict(clocks=len(sample), commands=len(self.writes)-len(host),fifo=len(host),
                    probes=len(self.queries),releases=results,outputs=sha256(sample).hexdigest())


def compile_dut(src, work, net):
    cmd = ["iverilog","-g2012","-s","loaded","-o","image"]
    if net:
        root = Path(os.environ["PDK_ROOT"])/"ihp-sg13cmos5l/libs.ref"
        cell = root/"sg13cmos5l_stdcell/verilog"
        ram = root/"sg13cmos5l_sram/verilog"
        files = [cell/"sg13cmos5l_udp.v",cell/"sg13cmos5l_stdcell.v",
                 ram/"RM_IHPSG13_1P_core_behavioral_bm_bist.v",ram/"RM_IHPSG13_1P_1024x16_c2_bm_bist.v",
                 net.resolve()]
        cmd += ["-DFUNCTIONAL","-DGATES","-DSIM"]
        identity = sha256(net.read_bytes()).hexdigest()
    else:
        files = sorted(p for p in src.glob("*.v") if not p.name.startswith("RM_IHP"))
        cmd.append("-I"+str(src))
        identity = sha256(b"".join(p.name.encode()+b"\0"+p.read_bytes()
                                    for p in sorted(files+list(src.glob("*.vh"))))).hexdigest()
    subprocess.run([*cmd,*files,HERE/"loaded.sv"],check=True,cwd=work)
    return identity


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    p=ArgumentParser(description=__doc__)
    p.add_argument("chip",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--gates",type=Path)
    args=p.parse_args()
    chip=args.chip.resolve()
    sys.path.insert(0,str(chip/"sw"))
    wave = Wave(setup())
    for low, high in [(4,4),(3,3),(2,2),(3,2),(1,1)]:
        wave.burst(low,high)
    work = args.out.resolve()
    work.mkdir()
    data = "".join(f"{v:04x}\n" for v in wave.levels)
    (work/"pins.hex").write_text(data)
    identity = compile_dut(chip/"src",work,args.gates)
    print("checking",len(wave.levels),"clocks",len(wave.writes),"writes",flush=True)
    with (work/"trace").open("w") as f:
        test=subprocess.run(["vvp","image",f"+size={len(wave.levels)}"],cwd=work,stdout=f,stderr=subprocess.STDOUT)
    trace = (work/"trace").read_text()
    if test.returncode or "ERROR:" in trace:
        raise ValueError(trace[-800:])
    row = wave.check(trace,args.gates)
    row.update(circuit=identity,gates=bool(args.gates),pins=sha256(data.encode()).hexdigest())
    print(json.dumps(row,indent=2))
    (work/"result.json").write_text(json.dumps(row,indent=2)+"\n")
