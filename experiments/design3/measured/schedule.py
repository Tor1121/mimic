# SPDX-License-Identifier: Apache-2.0
"""One arbitrary scheduling transition, including control changes and reset."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
V = json.loads((HERE.parent / "identity.json").read_bytes())["variants"]
# The normal run uses no assumptions. Separate existential problems guard
# against a constant enable or a hidden initialization of the machine.
EXAMPLES = {
    "paused": "s_m 1 active 0 force_valid 1 phase 1 delay 31",
    "slot": "s_m 1 en 0 forced 1 exec_valid 1 stall 1 s_fire 0 force_valid 0",
    "child": "s_m 1 forced 0 exec_valid 1 s_run 1 stall 1 s_fire 0 force_valid 0",
    "overwrite": "s_m 1 forced 0 s_ok 1 s_child 1 force_valid 1",
    "load": "s_m 1 s_ok 1 s_wait 1 forced 0 s_post 31",
    "release": "s_m 1 s_poll 1 delay 31 irq 0",
    "expiry": "s_m 1 s_poll 1 delay 31 s_fire 1 irq 255",
    "force_abort": "s_m 1 s_fire 1 force_valid 1 forced 1 phase 1",
    "immediate": "s_m 1 s_run 1 forced 1 en 0 s_mov 1 phase 1 delay 17",
    "resume": "s_m 1 s_sub 1 delay 1 force_valid 1",
    "legacy": "s_m 0 s_post 21 forced 1 s_ok 1 s_child 0",
    "restart": "s_m 1 restart 1 force_valid 1 s_ok 1",
}
CHANGES = {
    "paused": ("if (!measured) begin phase", "if (!measured || !active) begin phase"),
    "retry": ("phase <= phase_n;\n                        if (!wait_stall)",
              "phase <= phase_n; exec_valid <= 0;\n                        if (!wait_stall)"),
    "count": ("delay <= delay - 5'd1;", "delay <= delay;"),
    "load": ("? 5'd0 : delay_field;", "? 5'd0 : (op == OP_IRQ ? 0 : delay_field);"),
    "consume": ("exec_valid <= exec_new;", "exec_valid <= exec_new || exec_valid;"),
    "pick": ("exec_valid ? exec_instr : mem_instr", "forced ? exec_instr : mem_instr"),
    "replace": ("exec_instr <= force_instr;", "if (!exec_valid) exec_instr <= force_instr;"),
    "restart": ("if (force_valid) begin\n                exec_instr",
                "if (force_valid && !restart) begin\n                exec_instr"),
    "reset": ("pc <= 5'd0;  isr <=", "pc <= 5'd1;  isr <="),
    "old": ("forced && ignore_forced_delay", "forced && !ignore_forced_delay"),
    "release": ("phase_n = irq[wait_index]", "phase_n = |irq"),
    "permission": ("forced | (en & tick)", "(forced & en) | (en & tick)"),
}
TIMEOUT = {
    "e1": ("pc <= wdt_vec;", "pc <= wdt_vec; if (measured) delay <= 0;"),
    "e2": ("if (measured) delay <= 5'd0;", "if (!measured) delay <= 5'd0;"),
}


def trial(rtl, folder, sm, variant, fault=None):
    if fault:
        old, new = TIMEOUT[variant] if fault == "timeout" else CHANGES[fault]
        assert rtl.count(old) == 1, fault
        rtl = rtl.replace(old, new)
    assert rtl.count("endmodule") == 1
    model = (HERE / "schedule.vh").read_text()
    case = rtl.replace("endmodule", f"localparam S_DISCARD = {int(variant == 'e2')};\n"
                                   + model + "\nendmodule")
    folder.mkdir()
    (folder / "case.v").write_text(case)
    plan = f"""read_verilog -formal case.v
chparam -set SM_ID {sm} -set MRX {int(sm==0)} -set SUPPORT_COMPAT 1 mimic_sm
prep -flatten -top mimic_sm
memory_map
async2sync
chformal -lower
opt_clean
check -assert
select -assert-any t:$assert
sat -seq 2 -prove-asserts -{'falsify' if fault else 'verify'} -dump_vcd violation.vcd -show s_state,s_expected,s_run,s_poll,s_ok,s_fire,s_sub,s_m,s_word,stall,rst_n,force_valid,restart
"""
    if not fault:
        for spec in EXAMPLES.values():
            fields = spec.split()
            fixed = "".join(f" -set {k} {v}" for k, v in zip(fields[0::2], fields[1::2], strict=True))
            plan += f"sat -seq 1 -set rst_n 1{fixed} -prove rst_n 0 -falsify -show s_state\n"
    (folder / "solve.ys").write_text(plan)
    with (folder / "log").open("wb") as f:
        subprocess.run(["yosys", "-Q", "-T", "solve.ys"], cwd=folder, stdout=f,
                       stderr=subprocess.STDOUT, check=True)
    log = (folder / "log").read_text().splitlines()
    answers = [l.split()[-1] for l in log if "SAT proof finished" in l]
    assert answers == (["FAIL!"] if fault else ["SUCCESS!"] + ["FAIL!"]*len(EXAMPLES)), answers
    assert (folder / "violation.vcd").exists() == bool(fault)
    print(variant, folder.name, "counterexample" if fault else "proved", flush=True)
    return sha256(case.encode()).hexdigest()


def check(variant, directory, first):
    path = V[variant]["src"] + ":mimic_sm.v"
    raw = subprocess.check_output(["git", "show", path], cwd=HERE)
    rtl = raw.decode()
    directory.mkdir()
    checks = {"sm0": trial(rtl, directory / "sm0", 0, variant)}
    if not first:
        for name in [*CHANGES, "timeout"]:
            checks[name] = trial(rtl, directory / name, 0, variant, name)
        for sm in (1, 2, 3):
            name = f"sm{sm}"
            checks[name] = trial(rtl, directory / name, sm, variant)
    return dict(src=V[variant]["src"], rtl=sha256(raw).hexdigest(), cases=checks)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    p = ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--first", action="store_true", help="only the base proof on SM0")
    args = p.parse_args()
    args.out.mkdir()
    result = {"predicted_bits": 57, "frames": 2, "witnesses": EXAMPLES,
              "model": sha256((HERE / "schedule.vh").read_bytes()).hexdigest(),
              "runner": sha256(Path(__file__).read_bytes()).hexdigest()}
    for v in ("e1", "e2"):
        result[v] = check(v, args.out / v, args.first)
    if not args.first:
        (args.out / "proof.json").write_text(json.dumps(result, indent=2) + "\n")
