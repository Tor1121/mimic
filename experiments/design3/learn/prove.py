# SPDX-License-Identifier: Apache-2.0
"""Check the lookup induction on each of the real machine IDs and retain negative witnesses."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from read import HERE, inspect, unpack


def check_constants():
    data = json.loads((HERE/"evidence/fair.json").read_bytes())
    inspect(data, "fair")
    regs = {a:v for _,_,flag,a,v,*_ in unpack(data)[:data["setup"]] if flag == 2}
    proof = (HERE/"steady.sv").read_text()
    for m in [0x40, 0x50]:
        for offset in [0,1,2,5,8]:
            assert f"32'h{regs[m+offset]:08x}" in proof


CASES = {
    "WRONG_KEY": "-set-at 1 phase 4 -set-at 1 key 8 -set-at 1 rearm 0",
    "WRONG_DATA": "-set-at 1 phase 5 -set-at 1 prior 6",
    "WRONG_PAGE": "-set-at 1 phase 8",
}
WITNESSES = [(n,"") for n in range(11)] + [
    (4," -set-at 1 key 0 -set-at 1 rearm 0"),
    (5," -set-at 1 key 0 -set-at 1 rearm 0"),
    (4," -set-at 1 rearm 1"), (5," -set-at 1 rearm 1")]


def specification(rtl, original, fault):
    static = "-DDIRECT" if b"direct_instr" in original else ""
    script = ""
    for i in [2, 3]:
        script += f"""read_verilog -formal "{rtl}"
chparam -set SM_ID {i} -set MRX 0 -set SUPPORT_COMPAT 1 mimic_sm
proc
expose mimic_sm/w:stall mimic_sm/w:cod_tx_flip mimic_sm/w:held_valid mimic_sm/w:div_cnt mimic_sm/w:div_frac
rename mimic_sm machine{i}
design -stash w{i}
"""
    script += f"""design -copy-from w2 machine2
design -copy-from w3 machine3
read_verilog -sv -formal {static} {("-D"+fault) if fault else ""} "{HERE/"steady.sv"}"
prep -top service -flatten
async2sync
chformal -lower
# Preserve arbitrary incoming machine state, including self-fed registers.
opt_clean
check -assert
select -assert-any t:$assert
select -assert-any t:$assume
"""
    if not fault:
        for i,(phase,extra) in enumerate(WITNESSES):
            script += f"sat -seq 1 -set-assumes -set-at 1 phase {phase}{extra} -show-inputs -dump_vcd case{i}.vcd\n"
        script += "sat -seq 2 -set-assumes -prove-asserts -verify -show-inputs -dump_vcd fail.vcd\n"
    else:
        script += f"sat -seq 2 -set-assumes {CASES[fault]} -prove-asserts -falsify -show-inputs -dump_vcd fault.vcd\n"
    return script


def run(chip, folder, fault):
    folder.mkdir()
    rtl = chip/"src/mimic_sm.v"
    original = rtl.read_bytes()
    (folder/"service.ys").write_text(specification(rtl,original,fault))
    with (folder/"log").open("w") as out:
        rc = subprocess.run(["yosys","-Q","-T","service.ys"],cwd=folder,stdout=out,stderr=subprocess.STDOUT)
    log = (folder/"log").read_text()
    if rc.returncode:
        raise ValueError(log[-1250:])
    assert original == rtl.read_bytes()
    if fault:
        assert "SAT proof finished - model found: FAIL!" in log and (folder/"fault.vcd").stat().st_size
    else:
        assert log.count("SAT solving finished - model found:")==len(WITNESSES)
        assert all((folder/f"case{i}.vcd").stat().st_size for i in range(len(WITNESSES)))
        assert "SAT proof finished - no model found: SUCCESS!" in log
    print(fault or "all phases", "OK", flush=True)
    return sha256(original).hexdigest()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    p=ArgumentParser(description=__doc__)
    p.add_argument("chip", type=Path)
    p.add_argument("out", type=Path)
    args=p.parse_args()
    check_constants()
    args.out.mkdir()
    proofs = [run(args.chip.resolve(), args.out/(f or "clean"),f) for f in ("",*CASES)]
    assert len(set(proofs))==1
    print("machine RTL", proofs[0])
