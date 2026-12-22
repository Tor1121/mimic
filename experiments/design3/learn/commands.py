# SPDX-License-Identifier: Apache-2.0
"""Prove that a lesson can only request SET PINS at an even slot in 2..30."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from read import HERE, inspect, unpack

SLOTS = [0, *range(7, 26)]


def page():
    upload = json.loads((HERE/"evidence/fair.json").read_bytes())
    inspect(upload,"fair")
    rows = unpack(upload)[:upload["setup"]]
    writes = [(a,w) for _,_,f,a,w,*_ in rows if f==2]
    code = [w for a,w in writes if a==28]
    assert len(code)==96
    assert [w for a,w in writes if a==27] == [0,32,64]
    # Verify both the store image and the instructions in SM2 at startup.
    loaded = [w for a,w in writes if a==16]
    assert loaded[6:32] == code[64:90] and loaded[32:] == code[64:90]
    setup = dict(writes)
    proof = (HERE/"author.sv").read_text()
    for offset in [0,1,2,5,8]:
        assert f"32'h{setup[0x40+offset]:08x}" in proof
    assert setup[31] == 0xe4000000 and code[64+15] == 0x4044
    return code[64:]


def opcodes(damaged):
    code = page()
    if damaged:
        # One instruction edit. IN Y,3 instead of IN Y,4.
        code[15] -= 1
    return "".join(f"{w:04x}\n" for w in code)


def specification(rtl, original, damaged):
    static = "-DDIRECT" if b"direct_instr" in original else ""
    script = f"""read_verilog -formal "{rtl}"
chparam -set SM_ID 2 -set MRX 0 -set SUPPORT_COMPAT 1 mimic_sm
proc
expose mimic_sm/w:stall mimic_sm/w:cod_tx_flip mimic_sm/w:held_valid mimic_sm/w:div_cnt mimic_sm/w:div_frac
rename mimic_sm machine2
read_verilog -sv -formal {static} "{HERE/"author.sv"}"
prep -top author -flatten
memory_map
async2sync
chformal -lower
opt_clean
check -assert
select -assert-any t:$assert
select -assert-any t:$assume
"""
    if damaged:
        script += "sat -seq 2 -set-assumes -set-at 1 slot 15 -prove-asserts -falsify -show-inputs -dump_vcd fault.vcd\n"
    else:
        for pos in SLOTS:
            script += f"sat -seq 1 -set-assumes -set slot {pos} -show-inputs -dump_vcd pos{pos}.vcd\n"
        script += "sat -seq 2 -set-assumes -prove-asserts -verify -show-inputs -dump_vcd fail.vcd\n"
    return script


def prove(chip, folder, damaged):
    folder.mkdir()
    (folder/"upload.hex").write_text(opcodes(damaged))
    rtl = chip/"src/mimic_sm.v"
    original = rtl.read_bytes()
    (folder/"author.ys").write_text(specification(rtl,original,damaged))
    with (folder/"log").open("w") as out:
        run = subprocess.run(["yosys","-Q","-T","author.ys"],cwd=folder,
                             stdout=out, stderr=subprocess.STDOUT)
    log = (folder/"log").read_text()
    if run.returncode:
        raise ValueError(log[-1800:])
    assert rtl.read_bytes()==original
    if damaged:
        assert "SAT proof finished - model found: FAIL!" in log and (folder/"fault.vcd").stat().st_size
    else:
        assert log.count("SAT solving finished - model found:")==len(SLOTS)
        assert all((folder/f"pos{i}.vcd").stat().st_size for i in SLOTS)
        assert "SAT proof finished - no model found: SUCCESS!" in log
    print("wrong shift detected" if damaged else "all writer steps OK", flush=True)
    return sha256(original).hexdigest()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("chip", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    args.out.mkdir()
    one = prove(args.chip.resolve(), args.out/"clean", False)
    two = prove(args.chip.resolve(), args.out/"short", True)
    assert one == two
    print("machine RTL", one)
