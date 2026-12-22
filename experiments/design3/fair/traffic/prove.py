# SPDX-License-Identifier: Apache-2.0
"""Prove page progress at every possible SPI access rate, including malformed bursts."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from progress import EXPOSE

MONITOR = "rank to_grant id hold pend addr fair_pages duplicate jump busy owner ask"
TRACE = "h_addr,h_we,h_re,host_sequenced,rank,to_grant,hold,owner,pend,ask,id,r,g,paid"


def job(folder, name, commands):
    script = folder / (name+".ys")
    script.write_text(commands)
    log = script.with_suffix(".log")
    with log.open("w") as f:
        run = subprocess.run(["yosys", "-Q", "-T", script.name], cwd=folder,
                             stdout=f, stderr=subprocess.STDOUT)
    output = log.read_text()
    if run.returncode:
        raise RuntimeError(output[-1400:])
    return output


def wiring(src, folder, execute=job):
    # Exercise the same combinational cone as in the complete core.
    code = f"""read_verilog -I{src} {src}/mimic_core.v
proc
expose -input mimic_core/w:bus_addr
select -module mimic_core
select w:sw_target %cie*
eval -table bus_addr -show sw_target
"""
    output = execute(folder, "decoder", code)
    rows = re.findall(r"^\s*7'([01]{7})\s+[|]\s+1'([01])\s*$",output,re.M)
    actual = {int(a,2):int(v) for a,v in rows}
    assert len(rows)==len(actual)==128
    for base in range(32,96,16):
        assert actual[base] and not actual[base+6] and not actual[base+7]
    print("all decoder addresses checked", flush=True)
    return [k for k in sorted(actual) if actual[k]]


def startup(src, folder, execute=job):
    code = f"""read_verilog -I{src} {src}/mimic_spi.v
read_verilog -formal -sv {HERE}/start.sv
prep -top startup -flatten
async2sync
chformal -lower
opt_clean
check -assert
select -assert-any t:$assert
select -assert-none t:$assume
sat -seq 7 -prove-asserts -verify -show running,we,re -dump_vcd start.vcd
"""
    output=execute(folder,"startup",code)
    assert output.count("SUCCESS!")==1
    print("no strobes at release",flush=True)


def wire_rates(src, folder, execute=job):
    show = "-show pulse,we,re,addr,fifo,last,long_word"
    code = f"""read_verilog -I{src} {src}/mimic_spi.v
read_verilog -formal -sv {HERE}/spi.sv
prep -top wires -flatten
async2sync
chformal -lower
opt_clean
check -assert
select -assert-any t:$assert
select -assert-none t:$assume
sat -seq 17 -prove-asserts -verify {show} -dump_vcd unexpected.vcd
"""
    # Also falsify stronger bounds on spacing for reads and writes.
    for side in ["we","re"]:
        code += (f"sat -seq 6 -set-at 2 {side} 1 -set-at 2 fifo 1 "
                 f"-set-at 6 fifo 1 -prove {side} 0 -prove-skip 5 -falsify "
                 f"{show} -dump_vcd fifo-{side}.vcd\n")
    output = execute(folder,"spi",code)
    assert output.count("SUCCESS!")==1 and output.count("FAIL!")==2
    for side in ["we","re"]:
        assert (folder/f"fifo-{side}.vcd").stat().st_size
    print("at least 4 or 16 clocks, two four-clock witnesses",flush=True)


def charge(src, folder, broken=False, execute=job):
    extra = "-DBAD_DECODE" if broken else ""
    name = "bad" if broken else "cost"
    goal = "-falsify" if broken else "-verify"
    code = f"""read_verilog -I{src} {src}/mimic_seq.v {src}/mimic_store.v
proc
expose -input mimic_store/w:m_dout
expose {' '.join('mimic_store/w:'+n for n in EXPOSE.split())}
read_verilog -formal -sv -DSTRUCTURE {HERE.parent}/progress.sv
proc
expose {' '.join('progress/w:'+n for n in MONITOR.split())}
read_verilog -formal -sv {extra} {HERE}/charge.sv
hierarchy -check -top charge
proc
flatten
memory_collect
opt_clean
async2sync
opt_expr -keepdc
opt_clean
chformal -lower
opt_clean
check -assert
select -assert-any t:$assert
select -assert-any t:$assume
sat -seq 2 -set-assumes -prove-asserts {goal} -show {TRACE} -dump_vcd {name}.vcd
"""
    examples = []
    if not broken:
        for i in range(4):
            examples += [f"-set-at 1 id {i} -set-at 1 ask 1 -set-at 1 h_re 1 -set-at 1 h_addr 39 -set-at 2 hold 15",
                         f"-set-at 1 id {i} -set-at 1 h_we 1 -set-at 1 h_addr 38 -set-at 1 hold 15 -set-at 1 duplicate 1"]
        examples += ["-set-at 1 id 0 -set-at 1 h_we 1 -set-at 1 h_addr 28 -set-at 1 ask 1 -set-at 2 rank 397",
                     "-set-at 1 rank 20 -set-at 2 rank 20 -set-at 1 h_re 1 -set-at 1 h_addr 39",
                     "-set-at 1 rank 20 -set-at 2 rank 22 -set-at 1 h_we 1 -set-at 1 h_addr 32 -set-at 1 host_sequenced 1"]
        for j, wanted in enumerate(examples):
            code += f"sat -seq 2 -set-assumes {wanted} -prove next 0 -falsify -show {TRACE} -dump_vcd case{j}.vcd\n"
    output = execute(folder,name,code)
    assert output.count("SUCCESS!")==int(not broken)
    assert output.count("FAIL!")==len(examples)+int(broken)
    if broken:
        assert (folder/"bad.vcd").stat().st_size
    else:
        assert all((folder/f"case{i}.vcd").stat().st_size for i in range(len(examples)))
    print(name, "OK", len(examples), "extra witnesses", flush=True)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    p = ArgumentParser(description=__doc__)
    p.add_argument("chip",type=Path)
    p.add_argument("result",type=Path)
    p.add_argument("--part",choices=["decoder","spi","store"])
    args=p.parse_args()
    src=args.chip.resolve()/"src"
    out=args.result.resolve()
    out.mkdir()
    files=["mimic_"+n+".v" for n in ["core","spi","seq","store"]]+["mimic_regs.vh"]
    ids={name:sha256((src/name).read_bytes()).hexdigest() for name in files}
    if args.part in [None,"decoder"]:
        mapping=wiring(src,out)
    if args.part in [None,"spi"]:
        startup(src,out)
        wire_rates(src,out)
    if args.part in [None,"store"]:
        charge(src,out)
        charge(src,out,True)
    if not args.part:
        assert ids=={name:sha256((src/name).read_bytes()).hexdigest() for name in files}
        (out/"source.json").write_text(json.dumps(dict(files=ids,sequenced=mapping),indent=2)+"\n")
