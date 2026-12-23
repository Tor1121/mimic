# SPDX-License-Identifier: Apache-2.0
"""Prove progress from reset and any host history, plus a negative control."""
import argparse
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent

EXPOSE = ("pg_busy pg_have pg_jump pg_sm pg_word pend wait_q refill ew "
          "fair_pages h_bus pg_page pend_page page_pins rx_have rx_look rx_poke rx_wr rx_addr ptr")
SHOW = "rank,left,handoff,to_grant,owner,hold,pend,busy,setup,go,word,have,jump,refill,wait_q,id,previous"


def prove(chip, folder, name):
    extra = {"idle": "", "structure": "-DSTRUCTURE", "priority": "-DPRIORITY",
             "poll": "-DPOLLING", "occupy": "-DOCCUPY"}[name]
    # Positive checks are one-step inductions over arbitrary state.
    negative = name in ("priority", "occupy")
    result = "-falsify" if negative else "-verify"
    show = "shape,live,hold,busy,word,ew,wait_q,jump,go,setup" if name == "structure" else SHOW
    src = chip / "src"
    job = f"""read_verilog -I{src} {src}/mimic_seq.v {src}/mimic_store.v
proc
expose -input mimic_store/w:m_dout
expose {' '.join('mimic_store/w:'+n for n in EXPOSE.split())}
read_verilog -formal -sv {extra} {HERE}/progress.sv
hierarchy -check -top progress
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
sat -seq 2 -set-assumes -prove-asserts {result} -show {show} -dump_vcd {name}.vcd
"""
    witnesses = []
    if name in ("idle", "poll"):
        for i in range(4):
            # One actual transition, requiring a captured request for
            # the fresh bound. Occupy even the rival slots for a backlog.
            fresh = 397 if i == 3 else 396
            witnesses.append(f"-set-at 1 id {i} -set-at 1 ask 1 -set-at 2 rank {fresh} "
                             f"-set-at 2 to_grant {fresh-99} -set-at 2 hold 15")
            witnesses.append(f"-set-at 1 id {i} -set-at 1 rank 397 -set-at 1 duplicate 0 "
                             f"-set-at 1 left 100 -set-at 1 hold 15 -set-at 1 pend {15 ^ (1 << ((i+1)%4))}")
            for same in (0, 1):
                witnesses.append(f"-set-at 1 id {i} -set-at 1 rank 496 -set-at 1 duplicate_same {same} "
                                 "-set-at 1 left 100 -set-at 1 pend 15")
    if name == "structure":
        for case in ("collision", "replacing", "on_jump"):
            for i in range(4):
                witnesses.append(f"-set-at 1 live 1 -set-at 1 id {i} -set-at 1 {case} 1")
    if name == "structure":
        trace = "id,hold,pend,owner,ask,host_load,pg_page,queued_page,collision,replacing,on_jump"
    else:
        trace = "id,rank,left,to_grant,hold,pend,owner,ask,duplicate,pg_page,queued_page"
    if name == "poll":
        trace += ",h_re,h_addr,status"
        # Demand a real PAGE_LOAD read on both sides of every example.
        reads = "-set-at 1 h_re 1 -set-at 2 h_re 1 -set-at 1 h_addr 29 -set-at 2 h_addr 29"
        witnesses = [f"{reads} {w}" for w in witnesses]
        # Also allow every harmless store status address under load.
        witnesses += [f"-set-at 1 h_re 1 -set-at 1 h_addr {a} -set-at 1 hold 15 "
                      "-set-at 2 h_re 1 -set-at 2 h_addr 29 -set-at 2 status 15"
                      for a in (27, 30, 31)]
    for wanted in witnesses:
        job += (f"sat -seq 2 -set-assumes {wanted} -prove second 0 -falsify "
                f"-show {trace}\n")
    path = folder / (name + ".ys")
    path.write_text(job)
    log = path.with_suffix(".log")
    with log.open("w") as f:
        subprocess.run(["yosys", "-Q", path.name], cwd=folder, check=True,
                       stdout=f, stderr=subprocess.STDOUT)
    output = log.read_text()
    assert output.count("SUCCESS!") == int(not negative)
    assert output.count("FAIL!") == len(witnesses) + int(negative)
    print(name, "OK", len(witnesses), "witnesses", log, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("chip", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    a.out.mkdir(exist_ok=False)
    for case in ("structure", "idle", "priority", "poll", "occupy"):
        prove(a.chip.resolve(), a.out.resolve(), case)
