# SPDX-License-Identifier: Apache-2.0
"""Induct over a single arbitrary clock of the four-probe recorder."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from mimic.store import StoreHost
from pair import Cable
from prove import STATE, expose
from quad import arm, PROGRAMS
from replay import check

HERE = Path(__file__).resolve().parent
HEAD = ("DIVIDER","EXEC","SHIFT","PADS","EXTRA")
NAMES = ("sample_four","write_four","address","bank")
DISPLAY = {
    "address": ("t,path,phase,reachable,valid,valid_bank,valid_counter,pc,target,bank_pc,bank_op,"
                "least,x,next_x,y,target_y,bank_cycles,bank_delay,before_bank,after_bank,"
                "up,down,bank_up,bank_down,mask,level"),
    "stream": ("t,mode,valid,prefix,phase,queues,storage,writing,slot,pc,tx_fill,rx_fill,"
               "osr,isr,pop,push,stall,link,word,dest,value,m_wen,expected,pointer")
}


def programs():
    cable = Cable()
    arm(StoreHost(cable))
    reg = cable.last
    check(all(reg[a] == v for a, v in ((0,0xf0f), (4,255), (5,32), (31,0xd4000000))),
          "different initial controls")
    config = [{k:reg[0x20+i*16+n] for k,n in zip(HEAD,(0,1,2,5,8),strict=True)}
              for i in range(4)]
    check(config[1]["EXTRA"] == 2048 and all(config[i]["EXTRA"] == 0 for i in (0,2,3)),
          "different link")
    return config, [list(PROGRAMS[k].instructions) for k in NAMES]


def header(src, name, folder, damage):
    config, code = programs()
    bank = name == "address"
    lanes = (2,3) if bank else (0,1)
    if damage:
        i, j, value = damage
        check(i in lanes and code[i][j] != value, "ineffective fault")
        code[i][j] = value
    rtl = src/"mimic_sm.v"
    direct = "-DDIRECT" if "direct_instr" in rtl.read_text() else ""
    script = ""
    for lane in lanes:
        words = code[lane]
        (folder/f"{lane}.hex").write_text("".join(f"{v:04x}\n" for v in words+[0]*(32-len(words))))
        opts = " ".join(f"-D{key}=32'h{value:08x}" for key,value in config[lane].items())
        script += f"""
read_verilog -I{src} {rtl}
chparam -set SM_ID {lane} -set MRX {int(lane==0)} -set SUPPORT_COMPAT 1 mimic_sm
proc
{expose("mimic_sm","stall cod_tx_flip held_valid div_cnt div_frac")}
rename mimic_sm machine{lane}
read_verilog -formal -sv {direct} -DUNIT=unit{lane} -DCHIP=machine{lane} -DPROGRAM="{lane}.hex" {opts} {HERE}/unit.svh
"""
    if not bank:
        script += f"""
read_verilog -I{src} {src}/mimic_store.v {src}/mimic_fifo.v
proc
expose -input mimic_store/w:m_dout
{expose("mimic_store", STATE)}
{expose("mimic_fifo","rx_wr rx_rd tx_wr tx_rd")}
"""
    return script + f"""
read_verilog -formal -sv {HERE}/{name}.sv
prep -top {name} -flatten
memory_map
async2sync
opt_clean
chformal -lower
opt_clean
check -assert
select -assert-any t:$assert
select -assert-any t:$assume
"""


def cases(name):
    if name == "address":
        slots = {f"bank-{i}": f"-set time_in {128*i} -set branch 1" for i in range(32)}
        slots["boot"] = "-set time_in 0 -set branch 0"
        for phase in range(2):
            for kind in (1,3):
                slots[f"reload-{kind}-{phase}"] = f"-set time_in {124+phase} -set branch {kind}"
        slots.update({"first-high":"-set time_in 5 -set branch 2",
                      "expire":"-set time_in 5 -set branch 3 -set x 0",
                      "stop":"-set time_in 7 -set branch 4", "park":"-set branch 5"})
        return slots
    slots = {}
    for mode, first in enumerate((0,4,8,12,16,20)):
        for phase in range(4):
            if mode==3 and not phase:
                continue
            slots[f"path-{mode}-{phase}"] = f"-set tick {first+phase} -set state {mode}"
    slots.update({"final":"-set state 2 -set tick 4095",
                  "wrap":"-set state 2 -set tick 0 -set pins 4194304",
                  "readback":"-set state 3 -set tick 2",
                  "match":"-set state 2 -set tick 5 -set pointer 0",
                  "refresh":"-set state 2 -set tick 6 -set refill 1"})
    return slots


CONTROLS = {
    "address": {"reload":(2,11,0xe05e), "bank":(3,16,0xdf03), "stop":(2,16,0xc005)},
    "stream": {"stride":(0,0,0x4003), "address":(1,1,0xa0c3), "cursor":(1,5,0xa043)}
}


def run(src, name, folder, edit, witnesses):
    folder.mkdir()
    ys = header(src, name, folder, edit)
    goal = "-falsify" if edit else "-verify"
    ys += f"sat -seq 2 -set-assumes -prove-asserts {goal} -show {DISPLAY[name]} -dump_vcd fail.vcd\n"
    for label, settings in witnesses.items():
        ys += f"sat -seq 1 -set-assumes {settings} -show-inputs -dump_vcd {label}.vcd\n"
    (folder/"check.ys").write_text(ys)
    with (folder/"log").open("w") as f:
        rc = subprocess.run(["yosys","-Q","-T","check.ys"], cwd=folder, stdout=f, stderr=f)
    check(rc.returncode == 0, "inspect "+str(folder/"log"))
    log = (folder/"log").read_text()
    outcome = "model found: FAIL!" if edit else "no model found: SUCCESS!"
    check(log.count("SAT proof finished")==1 and log.count("SAT proof finished - "+outcome)==1,
          "wrong SAT result")
    check(log.count("SAT solving finished - model found:")==len(witnesses), "missing cover")
    actual = {p.stem for p in folder.glob("*.vcd") if p.stat().st_size}
    check(actual == ({"fail"} if edit else set(witnesses)), "missing or unexpected trace")
    print(name, folder.name, "detected" if edit else "proved", flush=True)


def inputs(src, name):
    files = [src/"mimic_sm.v", src/"mimic_regs.vh"]
    if name == "stream":
        files.extend((src/"mimic_fifo.v", src/"mimic_store.v"))
    files.extend(HERE/file for file in ("quad.pio", "quad.py", "unit.svh", name+".sv"))
    return {p.name:sha256(p.read_bytes()).hexdigest() for p in files}


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("chip", type=Path)
    p.add_argument("name", choices=list(CONTROLS))
    p.add_argument("work", type=Path)
    p.add_argument("--quick", action="store_true")
    args = p.parse_args()
    src = args.chip.resolve()/"src"
    root = args.work.resolve()
    root.mkdir()
    name = args.name
    signature = inputs(src, name)
    witnesses = {} if args.quick else cases(name)
    run(src, name, root/"clean", None, witnesses)
    if not args.quick:
        check(witnesses, "need coverage")
        for label, edit in CONTROLS[name].items():
            run(src, name, root/label, edit, {})
        check(signature==inputs(src, name), "sources changed")
        config, _ = programs()
        out = dict(inputs=signature, config=config, cases=list(witnesses), detected=CONTROLS[name])
        (root/"proof.json").write_text(json.dumps(out, indent=2)+"\n")
