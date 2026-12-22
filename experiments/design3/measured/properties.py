# SPDX-License-Identifier: Apache-2.0
"""Prove the new behaviours in the staged RTL with arbitrary symbolic inputs."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
INJECT = {
    "bypass": ("mov_pins ? mov_val[sel]", "mov_pins ? 1'b1"),
    "direction": ("op == OP_MOV && hi == 3'd0", "op == OP_MOV"),
    "stale": ("held_valid <= allow_write", "held_valid <= 1'b1"),
    "side": ("assign pins_mask = ip_mask | ss_pins", "assign pins_mask = ip_mask | (ss_pins & {32{allow_write}})"),
    "fifo": ("(!measured || cfg_extctrl[31])", "1'b1"),
    "peek": ("pop_instr = !peek", "pop_instr = 1'b1"),
    "child": ("measured && forced && exec_new", "1'b0"),
    "stalled": ("measured & child_blocked", "1'b0"),
    "irq": ("wait_index <= irqn", "wait_index <= ~irqn"),
    "delay": ("if (!(measured && forced))", "if (1'b1)"),
}
COVERS = {
    "suppressed": "p_write 1 p_mov 1 p_allowed 0 p_pin_side 1",
    "direction": "p_write 1 p_mov 1 p_dir 1 p_enable 0 p_dir_side 1",
    "peek": "evaluate 1 op 4 p_peek 1 tx_empty 0",
    "indexed": "evaluate 1 op 4 p_need 1 idx 31 rx_push 1",
    "force": "forced 1 en 0 exec_new 1 stall 0",
    "child": "evaluate 1 exec_valid 1 stall 1 forced 0",
    "wait": "p_wait 1 exec_valid 0 phase 0",
    "paused": "phase 1 forced 1 stall 0 delay 17",
}


def check(src, root, sm, fault):
    rtl = (src/"mimic_sm.v").read_text()
    ref = (HERE/"observations.vh").read_text()
    expected = json.loads((HERE.parent/"identity.json").read_text())["variants"]["e1"]["src"]
    assert subprocess.check_output(["git", "hash-object", "mimic_sm.v"], cwd=src) == \
        subprocess.check_output(["git","rev-parse",expected+":mimic_sm.v"],cwd=HERE)
    key = fault or "sm"+str(sm)
    place = root/key
    place.mkdir()
    if fault:
        old, new = INJECT[fault]
        assert rtl.count(old)==1
        rtl=rtl.replace(old,new)
    site = "    input  wire        clk,"
    assert rtl.count(site)==1 and rtl.count("endmodule")==1
    rtl=rtl.replace(site,"    input wire [4:0] p_pin,\n"+site)
    (place/"case.v").write_text(rtl.replace("endmodule",ref+"\nendmodule"))
    covers = ""
    if not fault:
        for match in COVERS.values():
            fields = match.split()
            sets = "".join(f" -set {k} {v}" for k,v in zip(fields[::2],fields[1::2],strict=True))
            covers += f"sat -set rst_n 1 -set measured 1{sets} -prove measured 0 -falsify\n"
    script = f"""read_verilog -formal -I{src} case.v
chparam -set SM_ID {sm} -set MRX {int(sm == 0)} -set SUPPORT_COMPAT 1 mimic_sm
prep -top mimic_sm -flatten
memory_map
async2sync
chformal -lower
opt_clean
check -assert
select -assert-any t:$assert
dffunmap
write_smt2 -wires test.smt2
"""
    if covers:
        # Retain the same combinational logic. The first tick can be
        # arbitrary, independent of reset or any reachable-state hypothesis.
        script += "chformal -assert -remove\n" + covers.replace("sat -set", "sat -seq 1 -set")
    (place/"prove.ys").write_text(script)
    with (place/"log").open("wb") as f:
        subprocess.run(["yosys","-Q","-T","prove.ys"],stdout=f,stderr=subprocess.STDOUT,cwd=place,check=True)
    results = [s.split()[-1] for s in (place/"log").read_text().splitlines() if "SAT proof finished" in s]
    assert results == ([] if fault else ["FAIL!"]*len(COVERS)), results
    # The monitor's p_seen is the sole initialized state. A posedge
    # assertion checks the previous transition at t=1, and the lowered
    # assertion becomes observable at t=2. Check all three frames on
    # clean RTL. For a changed D input, require a failure on that last
    # frame, with a counterexample trace.
    delayed = fault in ("stale","child","irq","delay")
    depth = "2:3" if delayed else "3"
    run = subprocess.run(["yosys-smtbmc", "--noprogress", "-t", depth, "--presat",
                          "-s", "bitwuzla", "--dump-vcd", "witness.vcd", "test.smt2"],
                         cwd=place, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    (place/"solver.log").write_text(run.stdout)
    assert run.returncode == int(bool(fault)), run.stdout[-750:]
    if fault:
        if delayed:
            assert "Checking assertions in step 2" in run.stdout
        assert re.search(r"Assert failed .*case\.v:", run.stdout), run.stdout[-750:]
        assert run.stdout.strip().endswith("Status: FAILED") and (place/"witness.vcd").is_file()
    else:
        assert run.stdout.count("Checking assertions in step")==3, run.stdout[-750:]
        assert run.stdout.strip().endswith("Status: PASSED")
    print(key, "fault detected" if fault else "proved and all antecedents exercised", flush=True)
    return sha256((place/"case.v").read_bytes()).hexdigest()


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    p=ArgumentParser(description=__doc__)
    p.add_argument("chip",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--sm",type=int,choices=range(4),nargs="+",default=list(range(4)))
    p.add_argument("--faults",nargs="*",choices=INJECT,default=list(INJECT))
    args=p.parse_args()
    src=args.chip.resolve()/"src"
    output=args.out.resolve()
    output.mkdir()
    receipt=dict(rtl=sha256((src/"mimic_sm.v").read_bytes()).hexdigest(), solver="bitwuzla",
                 frames=3, harness=sha256(Path(__file__).read_bytes()).hexdigest(),
                 reference=sha256((HERE/"observations.vh").read_bytes()).hexdigest(),
                 covers=COVERS, checks={})
    for name in args.faults:
        receipt["checks"][name]=check(src,output,0,name)
    for sm in args.sm:
        receipt["checks"][f"sm{sm}"]=check(src,output,sm,None)
    (output/"proof.json").write_text(json.dumps(receipt,indent=2)+"\n")
