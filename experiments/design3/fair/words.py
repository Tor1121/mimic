# SPDX-License-Identifier: Apache-2.0
"""Read, keep, sequence and finish every word of every page. Check three broken copies."""
from pathlib import Path
import argparse
import subprocess

from progress import EXPOSE, HERE

CASES = {
    "transfer": None,
    "wrong_page": ("f_page ? {pg_page, pg_word[4:0]}", "f_page ? {pg_page ^ 5'd1, pg_word[4:0]}"),
    "wrong_host": ("= h_wdata[4:0];  n_hold[h_wdata[9:8]]", "= h_wdata[4:0] ^ 5'd1;  n_hold[h_wdata[9:8]]"),
    "skip": ("n_pg_word = pg_word + 6'd1;", "n_pg_word = pg_word + 6'd2;"),
}


def prove(src, out, name):
    change = CASES[name]
    source = src/"mimic_store.v"
    if change is not None:
        before, after = change
        text = source.read_text()
        if text.count(before) != 1:
            raise ValueError("Unknown fault site")
        source = out/(name+".v")
        source.write_text(text.replace(before, after))
    nets = EXPOSE+" f_page m_addr m_ren m_wen pg_data"
    base = f"""read_verilog -I{src} {src}/mimic_seq.v {source}
proc
expose -input mimic_store/w:m_dout
expose {' '.join('mimic_store/w:'+n for n in nets.split())}
read_verilog -formal -sv -I{HERE} -DSTRUCTURE -DTRANSFER {HERE}/progress.sv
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
"""
    traces = "live,id,owner,word,eng_imem,f_page,pg_page,m_addr,pg_data,m_dout,setup,go,write_jump,jump,host_load,wait_q,h_we,h_re,h_addr,addr"
    extra = {"wrong_host": "-set-at 1 on_jump 1 -set-at 1 live 1",
             "skip": "-set-at 1 word 7 -set-at 1 live 1",
             "wrong_page": "-set-at 1 word 31 -set-at 1 live 1"}.get(name,"")
    job = base + (f"sat -seq 2 -set-assumes {extra} -prove-asserts {'-falsify' if change else '-verify'} "
                  f"-show {traces} -dump_vcd {name}.vcd\n")
    kinds = (("f_page", 31, ""), ("eng_imem", 31, ""), ("write_jump", 32, ""),
             ("write_jump", 32, "-set-at 1 wait_q 1 -set-at 1 h_re 1"))
    if not change:
        for kind, word, constraints in kinds:
            job += (f"sat -seq 2 -set-assumes -set-at 1 live 1 -set-at 1 {kind} 1 "
                    f"-set-at 1 word {word} {constraints} -prove second 0 "
                    f"-falsify -show {traces}\n")
    script = out/(name+".ys")
    script.write_text(job)
    log = out/(name+".log")
    with log.open("x") as stream:
        subprocess.run(["yosys", "-Q", script.name], stdout=stream, stderr=subprocess.STDOUT,
                       cwd=out, check=True)
    result = log.read_text()
    if result.count("SUCCESS!") != int(not change) or result.count("FAIL!") != (1 if change else len(kinds)):
        raise ValueError("Unexpected proof outcome")
    print(name, "counterexample" if change else "proved with four activity witnesses", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("chip", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    a.out.mkdir()
    for key in CASES:
        prove(a.chip.resolve()/"src", a.out.resolve(), key)
