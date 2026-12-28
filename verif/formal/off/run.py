# SPDX-License-Identifier: Apache-2.0
"""Run with OSS CAD Suite on PATH, from any directory."""
import argparse
import concurrent.futures
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE.parent / "program"), str(HERE.parents[1] / "mutation")]
import refill
import mutate

MAIN = "c64a6f32227bf3b17733b98317a4efacb48051ac"
SM = "mimic_sm.v"
CORE = "mimic_core.v"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True)


def solve(script, cwd=HERE):
    result = subprocess.run(["yosys", "-Q", "-T", "-p", script], cwd=cwd,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if result.returncode:
        raise RuntimeError(result.stdout[-1500:])
    for answer, marker in [(True, "no model found: SUCCESS!"), (False, "model found: FAIL!")]:
        if "SAT proof finished - " + marker in result.stdout:
            return answer
    raise RuntimeError(result.stdout[-1000:])


def transition(src, machine, name, work):
    # Cut each flop once, including those with aliases on debug ports.
    path = work / (name + ".json")
    subprocess.run(["yosys", "-q", "-p", f"""
read_verilog -I{src} {src / SM}
chparam -set SM_ID {machine} -set MRX {int(machine == 0)} -set SUPPORT_COMPAT 1 mimic_sm
proc
check -assert
write_json {path}
"""], check=True)
    mod = json.loads(path.read_text())["modules"]["mimic_sm"]
    ports = mod["ports"]
    resets = {}
    for key, cell in list(mod["cells"].items()):
        if cell["type"] != "$adff":
            continue
        pins, params = cell["connections"], cell["parameters"]
        assert pins["CLK"] == ports["clk"]["bits"] and int(params["CLK_POLARITY"]) == 1
        assert pins["ARST"] == ports["rst_n"]["bits"] and int(params["ARST_POLARITY"]) == 0
        reg, = [n for n, v in mod["netnames"].items()
                if v["bits"] == pins["Q"] and n not in ports]
        resets[reg] = params["ARST_VALUE"]
        ports["q_" + reg] = dict(direction="input", bits=pins["Q"])
        if reg != "div_late":
            ports["d_" + reg] = dict(direction="output", bits=pins["D"])
        del mod["cells"][key]
    if name == "gold":
        # Unused inputs so both interfaces match.
        ports["q_div_late"] = dict(direction="input", bits=[1000000])
        ports["pads_now"] = dict(direction="input", bits=list(range(1000001, 1000017)))
    else:
        del resets["div_late"]
    assert len(resets) == 27
    path.write_text(json.dumps({"modules": {name: mod}}))
    return resets


def off(src, machine, work):
    gold = transition(work, machine, "gold", work)
    gate = transition(src, machine, "gate", work)
    assert gold.keys() == gate.keys()
    # Bit 4 clear gives pads_now == pins[15:0]. Bit 6 is pio_options[2].
    step = solve(f"""
read_json {work}/gold.json
read_json {work}/gate.json
miter -equiv -flatten gold gate pair
hierarchy -top pair
delete -input pair/w:in_pads_now
connect -set in_pads_now in_pins[15:0]
opt -full
check -assert
select -assert-none t:*ff* t:*latch*
sat -set in_pio_options[2] 0 -prove trigger 0
""")
    return gold == gate and step


def measured(src, machine, work):
    # Same induction harness, defines and depth as tick.sh measured.
    smt = work / "step.smt2"
    script = refill.build(src, machine, "").replace("-DMEASURED", "-DMEASURED -DINDUCT")
    subprocess.run(["yosys", "-q", "-p", script + f"dffunmap; write_smt2 -wires {smt}"],
                   cwd=refill.HERE, check=True)
    return smtbmc(smt, "2")


def smtbmc(smt, depth):
    result = subprocess.run(["yosys-smtbmc", "-s", "bitwuzla", "--presat", "--unroll",
                             "--noprogress", "-t", depth, smt], capture_output=True, text=True)
    if result.returncode == 0 and "Status: PASSED" in result.stdout:
        return True
    if result.returncode == 1 and "Assert failed" in result.stdout and "Status: FAILED" in result.stdout:
        return False
    raise RuntimeError(result.stdout + result.stderr)


def faults():
    # Reuse only exact matching entries, including the generator's edit.
    archive = (refill.HERE / "refill/results.txt").read_text().splitlines()
    previous = {row.split(" SM0 ")[0] for row in archive
                if row.endswith(" SM0 SM1 SM2 SM3 caught by compare.sv (MEASURED, depth 4)")}
    sites, recorded = [], []
    for file in [CORE, SM]:
        diff = git("diff", "-U0", MAIN, "--", "src/" + file)
        lines = set()
        for first, count in re.findall(r"^@@ .*?\+(\d+)(?:,(\d+))? @@", diff, re.M):
            lines.update(range(int(first), int(first) + int(count or 1)))
        for fault in mutate.all_candidates([file]):
            line = int(fault[-1].split(":")[1])
            if line in lines:
                (recorded if fault[-1] in previous else sites).append(fault)
    assert (len(sites), len(recorded)) == (30, 13), "review changed lines and edit table"
    return sites, recorded


def age(src, work):
    history = (HERE / "history.vh").read_text()
    core = (src / CORE).read_text().replace("    generate", history + "\n    generate", 1)
    core = core.replace(".pads_now(sampled),", """.pads_now(sampled),
                .expected_now({pins[31:16],direct}), .expected_base({pins[31:16],based}),
                .expected_mode(pio_compat[6]),""")
    sm = (src / SM).read_text().replace("// environment", """
    input wire [31:0] expected_now, expected_base,
    input wire expected_mode,""").replace("endmodule", (HERE / "operands.vh").read_text() + "\nendmodule")
    (work / "age.v").write_text(core + "\n" + sm)
    others = " ".join(str(src / f) for f in mutate.CORE if f not in (CORE, SM))
    # Arbitrary configuration, instruction and non-pin operands at every
    # step. Leave the two synchronizer flops and stage in the circuit.
    cuts = "sync_bypass in_inv drv_out drv_oe loopback pio_compat virtual_pins".split()
    cuts += ["g_sm*.u_sm." + n for n in
             "instr cfg_pinctrl cfg_execctrl x y isr osr status".split()]
    subprocess.run(["yosys", "-q", "-p", f"""
read_verilog -defer -I{src} {others}
read_verilog -formal -defer -I{src} {work}/age.v
hierarchy -top mimic_core
proc
flatten
delete -output mimic_core/o:*
cutpoint {' '.join('mimic_core/w:' + n for n in cuts)}
opt_clean
async2sync
chformal -lower
opt -full
check -assert
select -assert-count 24 t:$assert
dffunmap
write_smt2 -wires {work}/age.smt2
"""], check=True)
    return smtbmc(work / "age.smt2", "3:4")


def shell():
    # The sole change outside the machines must be this extra input.
    assert set(git("diff", "--name-only", MAIN, "--", "src/*.v*").split()) == {
        "src/" + SM, "src/" + CORE}
    old = git("show", MAIN + ":src/" + CORE)
    new = (mutate.SRC / CORE).read_text()
    assert new.count(".pads_now(sampled), ") == 1
    assert new.replace(".pads_now(sampled), ", "") == old
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / CORE).write_text(old.replace("mimic_core", "main_core").replace("mimic_sm", "main_sm"))
        (work / SM).write_text(git("show", MAIN + ":src/" + SM).replace("mimic_sm", "main_sm"))
        subprocess.run(["iverilog", "-g2012", "-I", mutate.SRC, "-s", "controls",
                        "-o", work / "sim", HERE / "controls.sv", work / CORE, work / SM,
                        *(mutate.SRC / f for f in mutate.CORE)], check=True)
        subprocess.run(["vvp", work / "sim"], check=True)


def edge(src):
    # At divider 1, a rising edge on input 0 recentres the divider.
    # With no fractional carry the two following clocks must both tick.
    return solve(f"""
read_verilog -I{src} {src / SM}
chparam -set SUPPORT_COMPAT 1 -set MRX 1 mimic_sm
prep -top mimic_sm
async2sync
opt_clean
check -assert
sat -seq 4 -set rst_n 1 -set-at 1 rst_n 0 -set clkdiv_restart 0 -set pio_options 4 -set cfg_clkdiv 65536 -set cfg_extctrl 8192 -set cfg_pinctrl 0 -set pad_oe 0 -set pins 1 -prove-skip 2 -prove div_cnt 0
""")


def check(fault):
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        src = mutate.planted(fault, tmp) if fault else mutate.SRC
        (work / SM).write_text(git("show", MAIN + ":src/" + SM))
        results = {
            "off": all([off(src, m, work) for m in range(4)]),
            "age": age(src, work),
            "measured": all(measured(src, m, work) for m in range(4)),
        }
        if all(results.values()):
            results["edge"] = edge(src)
        catches = [name for name, passed in results.items() if not passed]
        if not fault and catches:
            raise RuntimeError(f"unmodified design failed {catches}")
        if fault and not catches:
            raise RuntimeError("survived " + fault[-1])
        return fault[-1] + "  " + " ".join(catches) if fault else "clean proofs passed"


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("run without -O")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--faults", action="store_true")
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    shell()
    print(check(None), flush=True)
    if args.faults:
        sites, recorded = faults()
        with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
            for row in pool.map(check, sites):
                print(row, flush=True)
        for fault in recorded:
            print(fault[-1], " archived")
