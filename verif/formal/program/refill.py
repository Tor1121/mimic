# SPDX-License-Identifier: Apache-2.0
"""Reset witnesses, two reference controls and every generated refill fault.

Run from any directory. Use --traces DIR to retain the six SM0 waveforms.
The unbounded comparison is run separately by run.sh measured.
"""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "mutation"))
import mutate

SM = "mimic_sm.v"
SHOW = ("run fetched pc tx_level tx_word tx_pop dut_stall osr no shiftctrl "
        "x y pop stall new_no new_osr new_pc").split()


def build(src, machine, control):
    # The same reset comparison as tick.sh measured-reset. No change to
    # the checker for a fault. A control changes only a reference parameter.
    flags = f"chparam -set {control} measured_step" if control else ""
    keep = " ".join("compare/w:" + name for name in SHOW)
    return f"""
read_verilog -formal -I{src} {src / SM}
chparam -set SM_ID {machine} -set MRX {int(machine == 0)} -set SUPPORT_COMPAT 1 mimic_sm
proc
expose mimic_sm/w:stall mimic_sm/w:div_cnt mimic_sm/w:div_frac mimic_sm/w:div_late mimic_sm/w:exec_instr mimic_sm/w:cod_tx_flip mimic_sm/w:active mimic_sm/w:evaluate mimic_sm/w:instr mimic_sm/w:child_blocked mimic_sm/w:wait_index mimic_sm/w:poll_irq
read_verilog -formal -sv -DMEASURED -DMACHINE=2'd{machine} reference.sv measured_step.sv compare.sv
{flags}
setattr -set keep 1 {keep}
prep -top compare -flatten
async2sync
chformal -lower
opt -full
check -assert
select -assert-any t:$assert
"""


def solve(src, query, expected, control="", machine=0):
    result = subprocess.run(["yosys", "-Q", "-T", "-p", build(src, machine, control) + query],
                            cwd=HERE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True)
    if result.returncode or expected not in result.stdout:
        raise RuntimeError(result.stdout[-2000:])


def faults():
    # The patch adds out_past and extends the refill expression. Include
    # the unchanged first line of refill too. Take the sites from the
    # repository generator, never from a hand-picked list of mutations.
    rtl = (mutate.SRC / SM).read_text()
    start = rtl.index("wire out_past =")
    end = rtl.index(";", rtl.index("wire refill =", start))
    sites = [m for m in mutate.all_candidates([SM]) if start <= m[1] < end]
    if len(sites) != 18:
        raise RuntimeError(f"review generator coverage: found {len(sites)} sites")
    for fault in sites:
        with tempfile.TemporaryDirectory() as work:
            src = mutate.planted(fault, work)
            print(fault[-1], end=" ", flush=True)
            for machine in range(4):
                solve(src, "sat -seq 4 -set-assumes -set inject 0 -prove-asserts -falsify",
                      "SAT proof finished - model found: FAIL!", machine=machine)
                print(f"SM{machine}", end=" ", flush=True)
            print("caught by compare.sv (MEASURED, depth 4)", flush=True)


# One tick per clock, right shift with autopull. Start with a NOP that
# fills the empty OSR. The next TX word has low nibble F for OUT Y, 4.
NOP, OUT_Y = 0xa042, 0x6044
FIRST, SECOND = 0x12345678, 0xdeadbeef
CASES = {
    # threshold, five fetched words after reset, tick of the second pop
    "exact":    (8,  [NOP, 0x6028, OUT_Y, NOP, NOP], 2),
    "past-out": (8,  [NOP, 0x6029, OUT_Y, OUT_Y, NOP], 3),
    "past-nop": (8,  [NOP, 0x6029, NOP, OUT_Y, NOP], 3),
    "cap-32":   (32, [NOP, 0x6027, 0x6060, OUT_Y, NOP], 3),
}


def witness(name, folder, control=""):
    threshold, words, refill = CASES[name]
    # SAT step 1 resets. In either negative control, step 3 is the
    # distinguishing OUT. Stop immediately after its state update.
    depth = 4 if control else 6
    shift = ((threshold % 32) << 25) | (1 << 19) | (1 << 17)
    query = [f"sat -seq {depth} -set-assumes -set enabled 1 -set inject 0",
             "-set restart_div 0 -set clkdiv 65536 -set execctrl 126976",
             f"-set pinctrl 0 -set shiftctrl {shift} -set irq 0 -set rx_level 0"]
    for tick, word in enumerate(words[:depth - 1], 1):
        level = 2 if tick == 1 else int(tick <= refill)
        data = FIRST if level == 2 else SECOND if level else 0
        for signal, value in (("fetched", word), ("tx_level", level), ("tx_word", data)):
            query.append(f"-set-at {tick + 1} {signal} {value}")
    if control:
        tag = "without-rule" if control == "DEFER_PAST 0" else "at-or-past"
        query.append("-prove-asserts -falsify")
        expected = "SAT proof finished - model found: FAIL!"
    else:
        # Existential traces only. These observations are never imposed
        # on the proof, either reference control or any planted fault.
        tag = name
        for tick in range(1, 6):
            pop = int(tick in (1, refill))
            blocked = int(name == "past-out" and tick == 3)
            query.append(f"-set-at {tick + 1} tx_pop {pop} -set-at {tick + 1} dut_stall {blocked}")
        query.append(f"-set-at {refill + 2} osr {SECOND} -set-at {refill + 2} no 0 -set-at 6 y 15")
        expected = "SAT solving finished - model found:"
    path = folder / (tag + ".vcd")
    query.append(f'-show {",".join(SHOW)} -dump_vcd "{path}"')
    solve(mutate.SRC, " ".join(query), expected, control)
    if not path.is_file():
        raise RuntimeError(f"missing trace for {tag}")
    print(tag, "counterexample" if control else "reached", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--traces", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work) if args.traces is None else args.traces.resolve()
        folder.mkdir(parents=True, exist_ok=True)
        for name in CASES:
            witness(name, folder)
        witness("past-out", folder, "DEFER_PAST 0")
        witness("exact", folder, "DEFER_EQUAL 1")
    faults()
