# SPDX-License-Identifier: Apache-2.0
"""From reset, kill individual edits with the same step checker and a specified stimulus."""

import argparse
from dataclasses import dataclass
from pathlib import Path
import subprocess
from prove import EXPOSE, HERE, digest


@dataclass(frozen=True)
class Fault:
    name: str
    site: str
    replacement: str
    first: int
    second: int = 0xa042
    selector: int = 0
    word: int = 0
    left: bool = False
    injection: int = 0
    direct: int = 0
    immediate: int = 0xa042


COMMON = (
    Fault("left bit", "sel - idx", "sel + idx", 0x80a0, 0x6001, word=0x80000000, left=True),
    Fault("outside field", "sel < idx", "sel <= idx", 0x80a0, 0x6001, selector=1, word=2),
    Fault("transparent", "held_valid <= allow_write;", "held_valid <= 1'b1;", 0x6001),
    Fault("direction", "held_dir <= wd;", "held_dir <= ~wd;", 0xe081),
    Fault("SET map", "held_set <= w_setmap;", "held_set <= 1'b0;", 0xe001),
    Fault("write data", "held_data <= res;", "held_data <= ~res;", 0xe001),
    Fault("level replay", "replay & ~held_dir", "replay & held_dir", 0xe001),
    Fault("MOV combined", "pio_options[0]", "1'b0", 0xa03b),
    Fault("forced delay", "pio_options[1]", "1'b0", 0xa042, injection=0xa342),
)
DIRECT = (
    Fault("immediate", "pio_options[2]", "1'b0", 0xe021, direct=3, immediate=0xe02a),
    Fault("pending EXEC", "exec_valid <= exec_valid;", "exec_valid <= 1'b0;", 0xa083, direct=3),
    Fault("IRQ retry", "phase <= phase;", "phase <= 1'b0;", 0xc020, 0xc020, direct=3),
    Fault("paused delay", "delay <= delay;", "delay <= 5'd0;", 0xa342, direct=3),
    Fault("stall word", "exec_instr <= direct_instr;", "exec_instr <= ~direct_instr;", 0xe021,
          direct=3, immediate=0x2080),
)


def edit(machine, cases):
    mark = "    reg [4:0]  delay;"
    if machine.count(mark) != 1:
        raise ValueError("Recheck fault selector site")
    machine = machine.replace(mark, "    (* anyconst *) wire [3:0] fault;\n" + mark)
    for i, case in enumerate(cases, 1):
        old, new = case.site, case.replacement
        if machine.count(old) != 1:
            raise ValueError(f"Ambiguous fault {case.name}")
        if old.endswith(";"):
            # Keep the assignment target and original width.
            prefix, old_rhs = old[:-1].split(" <= ")
            new_lhs, new_rhs = new[:-1].split(" <= ")
            assert prefix == new_lhs
            expr = f"{prefix} <= fault == 4'd{i} ? ({new_rhs}) : ({old_rhs});"
        else:
            expr = f"(fault == 4'd{i} ? ({new}) : ({old}))"
        machine = machine.replace(old, expr)
    return machine


def trial(i, case, fast):
    # Frame 1 resets. Frames 2 and 3 execute the stimulus. Frame 4
    # observes storage and runs one ordinary NOP where allowed by PC.
    fixed = {
        "enabled": 1, "combined_mov": 1, "no_delay": 1,
        "clkdiv": 65536, "execctrl": 0x7f000 + (case.selector << 19),
        "shiftctrl": 0x40000 if case.left else 0xc0000, "pinctrl": 0x10400000,
        "restart": 0, "restart_div": 0, "tx_level": int(bool(case.word)),
        "tx_word": f"32'h{case.word:08x}", "rx_level": 0, "pins": 0, "irq": 0,
        "inject": 0, "injected": case.injection,
    }
    if fast:
        fixed.update(direct=0, immediate=case.immediate)
    args = " ".join(f"-set {k} {v}" for k, v in fixed.items())
    args += f" -set-at 2 fetched {case.first} -set-at 3 fetched {case.second}"
    if case.injection:
        args += " -set-at 2 inject 1"
    if case.direct:
        args += f" -set-at {case.direct} direct 1"
    # Check both on exactly this stimulus. A satisfiable failing case
    # is required, so inconsistent assumptions cannot count as a hit.
    return [f"sat -seq 4 -set-assumes -set dut.fault {fault} {args} -prove-asserts {goal}"
            for fault, goal in [(0, "-verify"), (i, f"-falsify -dump_vcd fault-{i}.vcd")]]


def control_script(cases, fast):
    ys = f"""read_verilog -formal mutant.v
chparam -set SM_ID 0 -set MRX 1 -set SUPPORT_COMPAT 1 mimic_sm
proc
expose {' '.join('mimic_sm/w:' + name for name in EXPOSE)}
read_verilog -sv -formal -DREACH -DMACHINE=2'd0 {"-DDIRECT" if fast else ""} "{HERE}/contract.sv" "{HERE}/induction.sv"
prep -top induction -flatten
async2sync
chformal -lower
opt -full
check -assert
select -assert-any t:$assert
"""
    for i, case in enumerate(cases, 1):
        ys += "\n".join(trial(i, case, fast)) + "\n"
    return ys


def run(chip, out):
    path = chip / 'src/mimic_sm.v'
    rtl = path.read_text()
    fast = 'direct_instr' in rtl
    cases = COMMON + (DIRECT if fast else ())
    out.mkdir()
    (out / 'mutant.v').write_text(edit(rtl, cases))
    (out / "check.ys").write_text(control_script(cases,fast))
    print(f"mimic_sm.v {digest(path)}", flush=True)
    n = 0
    with (out / 'check.log').open("w") as log, subprocess.Popen(
            ["yosys", "-Q", "-T", "check.ys"], cwd=out, text=True, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT) as tool:
        for line in tool.stdout:
            log.write(line)
            if "SAT proof finished" in line:
                expected = "model found: FAIL" if n % 2 else "no model found: SUCCESS"
                if expected not in line:
                    raise RuntimeError(line)
                if n % 2:
                    print(f'{n//2 + 1:02d} {cases[n//2].name}: clean passed, fault detected', flush=True)
                n += 1
        if tool.wait() or n != 2*len(cases):
            raise SystemExit(f"Expected {2*len(cases)} results, saw {n}. See {log.name}")
    if len(list(out.glob('fault-*.vcd'))) != len(cases):
        raise SystemExit('Missing witnesses')


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("chip", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    run(args.chip, args.output)
