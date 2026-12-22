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
    extra = {"idle": "", "structure": "-DSTRUCTURE", "priority": "-DPRIORITY"}[name]
    # Both positive checks are one-step inductions over arbitrary state.
    result = "-falsify" if name == "priority" else "-verify"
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
    if name == "idle":
        for i in range(4):
            for bound in (397, 496):
                job += (f"sat -seq 1 -set-assumes -set id {i} -set rank {bound} "
                        "-prove rank 0 -falsify -show id,rank,left,to_grant,hold,pend,owner\n")
    path = folder / (name + ".ys")
    path.write_text(job)
    log = path.with_suffix(".log")
    with log.open("w") as f:
        subprocess.run(["yosys", "-Q", path.name], cwd=folder, check=True,
                       stdout=f, stderr=subprocess.STDOUT)
    output = log.read_text()
    assert output.count("SUCCESS!") == int(name != "priority")
    assert output.count("FAIL!") == {"idle": 8, "priority": 1, "structure": 0}[name]
    print(name, "OK", log, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("chip", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    a.out.mkdir(exist_ok=False)
    for case in ("structure", "idle", "priority"):
        prove(a.chip.resolve(), a.out.resolve(), case)
