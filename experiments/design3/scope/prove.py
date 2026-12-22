# SPDX-License-Identifier: Apache-2.0
"""One-step acquisition invariant. Covers include boot, refresh, wrap and discard."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from capture import PROGRAMS, arm
from mimic.store import StoreHost
from replay import Bus, STEP, check

HERE = Path(__file__).resolve().parent
STATE = ("pend m_addr m_din m_wen m_ren refill ptr pg_busy wait_q rx_run rx_addr rx_sm "
         "rx_have rx_look rx_poke rx_wr rx_word tx_run tx_have ans_have")
DETAILS = ("p,m,c,prev,pins,pc,slot,valid,legal,clean,sampling,writer_ok,queues,storage,"
           "x,y,isr,osr,ss,state,prefix,next_prefix,link,source_fill,tx_fill,fill,pop,stall,"
           "push,data,expected,slot,tx_head,rx_head,pending,take,have,refill,m_wen,dest,value")
CASES = {f"{key}-{p}": f"-set mode {m} -set phase {p}" for m, key in enumerate(("start", "run"))
         for p in range(10)}
CASES.update({"reload": "-set mode 1 -set phase 9 -set cursor 1022",
              "alias": "-set mode 1 -set phase 5 -set pointer 0 -set cursor 0",
              "refresh": "-set mode 1 -set phase 6 -set refill 1",
              "at-wrap": "-set mode 2 -set pins 65536",
              "freeze": "-set mode 1 -set phase 9 -set cursor 40 -set pins 65536",
              "frozen": "-set mode 3 -set phase 0",
              "frozen-wrap": "-set mode 3 -set phase 1",
              "discard": "-set mode 4 -set phase 1",
              "discard-wrap": "-set mode 4 -set phase 2",
              "drop": "-set mode 5 -set phase 2",
              "drop-wrap": "-set mode 5 -set phase 3"})


def image():
    host = StoreHost(Bus())
    arm(host)
    writes = [(a, n) for _, _, f, a, n, _, _ in STEP.iter_unpack(host.bus.steps) if f == 2]
    cfg = dict(writes)
    want = {0:0x707, 4:7, 31:0xd4000000, 32:0x10000, 33:0, 34:0x1e90000, 37:0,
            40:0, 48:0x10000, 49:0x1000c180, 50:0x1090000, 53:0, 56:0x800, 54:1023}
    check(all(cfg[a] == n for a, n in want.items()), "setup changed")
    check([v for a, v in writes if a == 15] == [256, 512, 1024], "SM selection")
    words = list(PROGRAMS["write_ring"].instructions)
    check(len(words) == 16 and [v for a, v in writes if a == 16][:17] == [0x4003]+words,
          "unexpected acquisition image")
    return words


def expose(module, signals):
    return "expose " + " ".join(module + "/w:" + n for n in signals.split())


def commands(src, fault, covers):
    rtl = src/"mimic_sm.v"
    direct = "-DDIRECT" if "direct_instr" in rtl.read_text() else ""
    script = ""
    for i, name in enumerate(("sampler", "writer")):
        script += f"""
read_verilog -I{src} {rtl}
chparam -set SM_ID {i} -set MRX {1-i} -set SUPPORT_COMPAT 1 mimic_sm
proc
{expose("mimic_sm","stall cod_tx_flip held_valid div_cnt div_frac")}
rename mimic_sm {name}
"""
    script += f"""
read_verilog -I{src} {src}/mimic_store.v {src}/mimic_fifo.v
proc
expose -input mimic_store/w:m_dout
{expose("mimic_store", STATE)}
{expose("mimic_fifo", "rx_wr rx_rd tx_wr tx_rd")}
read_verilog -sv -formal {direct} {HERE}/acquire.sv
prep -top acquire -flatten
memory_map
async2sync
opt_clean
chformal -lower
opt_clean
check -assert
select -assert-any t:$assert
select -assert-any t:$assume
"""
    goal = "-falsify" if fault else "-verify"
    script += f"sat -seq 2 -set-assumes -prove-asserts {goal} -show {DETAILS} -dump_vcd fail.vcd\n"
    if covers:
        for key, terms in CASES.items():
            script += f"sat -seq 1 -set-assumes {terms} -show p,m,c,pins -dump_vcd {key}.vcd\n"
    return script


def job(src, folder, fault=None, covers=False):
    folder.mkdir()
    words = image()
    if fault == "align":
        words[6] = 0x6070  # shift by 16 instead of 15
    elif fault == "wrap":
        words[11] = 0xa043  # reload zero instead of X
    elif fault == "stop":
        words[12] = 0x0003  # never inspect the IRQ
    elif fault == "drain":
        words[15] = 0x0003  # resume recording after a discard
    elif fault:
        raise ValueError("unknown control")
    (folder/"write.hex").write_text("".join(f"{w:04x}\n" for w in words+[0]*16))
    ys = commands(src, fault, covers)
    (folder/"check.ys").write_text(ys)
    with (folder/"log").open("w") as f:
        proc = subprocess.run(["yosys","-Q","-T","check.ys"], cwd=folder, stdout=f,
                              stderr=subprocess.STDOUT)
    check(proc.returncode == 0, "see "+str(folder/"log"))
    raw = (folder/"log").read_text()
    success = "SAT proof finished - no model found: SUCCESS!"
    failure = "SAT proof finished - model found: FAIL!"
    check(raw.count("SAT proof finished") == 1 and raw.count(failure if fault else success) == 1,
          "proof result")
    check(raw.count("SAT solving finished - model found:") == (len(CASES) if covers else 0),
          "empty cover")
    wanted = {"fail"} if fault else set(CASES if covers else ())
    check({f.stem for f in folder.glob("*.vcd") if f.stat().st_size} == wanted, "missing witness")
    print(folder.name, "detected" if fault else "proved", flush=True)


def sources(src):
    files = [src/name for name in ("mimic_sm.v","mimic_store.v","mimic_fifo.v","mimic_regs.vh")]
    files += [HERE/path for path in ("acquire.sv","record.pio","capture.py","prove.py")]
    return {p.name:sha256(p.read_bytes()).hexdigest() for p in files}


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("chip", type=Path)
    p.add_argument("work", type=Path)
    p.add_argument("--quick", action="store_true", help="check induction only")
    args = p.parse_args()
    args.work.mkdir()
    src = args.chip.resolve()/"src"
    inputs = sources(src)
    job(src, args.work/"clean", covers=not args.quick)
    if not args.quick:
        faults = ["align", "wrap", "stop", "drain"]
        for fault in faults:
            job(src, args.work/fault, fault)
        check(inputs == sources(src), "inputs changed")
        doc = dict(inputs=inputs, witnesses=list(CASES), detected=faults)
        (args.work/"proof.json").write_text(json.dumps(doc, indent=2)+"\n")
