# SPDX-License-Identifier: Apache-2.0
"""Five planted faults change only what a register holds after reset. Nothing
can see that value.

Every flip-flop of the whole chip becomes an input (what it holds) and an
output (what it takes next). All hold their reset values, except the register
in question, which may hold anything. A solver then shows that every output
and every next value is the same whatever that register holds, for every
input. So after one clock the chip with the fault is in the same state as the
chip without it.

Three things stay free in both copies: the reset's own two flip-flops, the
one on the falling edge, and what the memory answers.

The same question about the machines' enable bits, where the reset value does
matter, must fail.

Needs Yosys 0.65 (oss-cad-suite 2026-06-01), named by MUTATE_YOSYS. Ten seconds."""
import collections
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mutate

YOSYS = os.environ.get("MUTATE_YOSYS", "yosys")
TOP = "tt_um_tor1121_mimic"
SM = r"u_core\.g_sm\[\d\]\.u_sm\."
REGISTERS = {
    "match_b_q": r"u_core\.match_b_q",
    "input_stage": r"u_core\.input_stage",
    "mode, all machines": r"u_core\.g_output_mode\[\d\]\.mode",
    "phase_hi": r"u_core\.(.*\.)?u_mrx\.phase_hi",
    "held_valid, all machines": SM + "held_valid",
}
BITS = {"match_b_q": 1, "input_stage": 16, "mode, all machines": 28, "phase_hi": 3, "held_valid, all machines": 4}
CONTROL = r"u_core\.sm_en.*|u_core\.r_ctrl.*"


def yosys(script, folder):
    return subprocess.run([YOSYS, "-q", "-p", script], cwd=folder, capture_output=True, text=True)


def open_up(folder):
    """The chip without its flip-flops, as cut.json. Returns its ports, and
    for each flip-flop its names and its reset value ('x': free)."""
    files = " ".join(str(mutate.SRC / f) for f in mutate.SHELL + mutate.CORE)
    run = yosys(f"""read_verilog -DMIMIC_SRAM_MACRO -I{mutate.SRC} {files}
        hierarchy -top {TOP}; proc; flatten; memory; opt_clean; write_json flat.json""", folder)
    if run.returncode:
        sys.exit(run.stdout + run.stderr)
    design = json.loads((folder / "flat.json").read_text())
    chip = design["modules"][TOP]
    names = collections.defaultdict(list)
    for name, net in chip["netnames"].items():
        for bit in net["bits"]:
            names[bit].append(name)
    held, taken, value, to_memory, from_memory = [], [], [], [], []
    for name, cell in list(chip["cells"].items()):
        kind, pins = cell["type"], cell["connections"]
        if kind in ("$adff", "$dff"):
            if "clk" not in names[pins["CLK"][0]]:
                sys.exit("another clock: " + name)
            width = len(pins["Q"])
            settled = (kind == "$adff" and "rst_ni" in names[pins["ARST"][0]]
                       and cell["parameters"]["CLK_POLARITY"].endswith("1"))
            reset = cell["parameters"].get("ARST_VALUE", "")[-width:].rjust(width, "0")
            held += pins["Q"]
            taken += pins["D"]
            value += list(reversed(reset)) if settled else ["x"] * width
        elif kind.startswith("RM_IHPSG13_"):
            for pin, bits in pins.items():
                (from_memory if pin.endswith("DOUT") else to_memory).extend(bits)
        elif re.search("ff|latch|mem", kind):
            sys.exit("state this script does not open: " + kind)
        else:
            continue
        del chip["cells"][name]
    for name, way, bits in (("held", "input", held), ("from_memory", "input", from_memory),
                            ("taken", "output", taken), ("to_memory", "output", to_memory)):
        chip["ports"][name] = {"direction": way, "bits": bits}
        chip["netnames"][name] = {"hide_name": 0, "bits": bits, "attributes": {}}
    design["modules"] = {"cut": chip}
    (folder / "cut.json").write_text(json.dumps(design))
    ports = {n: (p["direction"], len(p["bits"])) for n, p in chip["ports"].items()}
    return ports, [names[bit] for bit in held], value


def unseen(folder, ports, names, value, pattern, count=None):
    """True if nothing depends on the registers that match, just after reset."""
    chosen = [i for i, n in enumerate(names) if any(re.fullmatch(pattern, x) for x in n)]
    if not chosen or count not in (None, len(chosen)):
        sys.exit(f"found {len(chosen)} bits for {pattern}")
    if any(value[i] == "x" for i in chosen):
        sys.exit("no reset value: " + pattern)
    n = len(value)
    inputs = [p for p in ports if ports[p][0] == "input" and p != "held"]
    outputs = [p for p in ports if ports[p][0] == "output"]
    lines = ["module both(" + ", ".join(f"input [{ports[p][1] - 1}:0] {p}" for p in inputs)
             + f", input [{n - 1}:0] free, output same);"]
    for copy in "ab":
        lines.append(f"wire [{n - 1}:0] held_{copy};")
        lines += [f"wire [{ports[p][1] - 1}:0] {p}_{copy};" for p in outputs]
        for i in range(n):
            anything = value[i] == "x" or (copy == "b" and i in chosen)
            lines.append(f"assign held_{copy}[{i}] = " + (f"free[{i}];" if anything else f"1'b{value[i]};"))
        lines.append(f"cut {copy}(.held(held_{copy}), " + ", ".join(
            [f".{p}({p})" for p in inputs] + [f".{p}({p}_{copy})" for p in outputs]) + ");")
    lines += ["assign same = " + " && ".join(f"{p}_a == {p}_b" for p in outputs) + ";", "endmodule"]
    (folder / "both.v").write_text("\n".join(lines))
    run = yosys("read_json cut.json; read_verilog both.v; hierarchy -top both; flatten; proc; opt -full; "
                "sat -verify -prove same 1 both", folder)
    if run.returncode and "proof did fail" not in run.stdout + run.stderr:
        sys.exit(run.stdout + run.stderr)
    return not run.returncode


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        chip = open_up(Path(tmp))
        print(len(chip[2]), "flip-flops,", chip[2].count("x"), "of them free")
        for name, pattern in REGISTERS.items():
            if not unseen(Path(tmp), *chip, pattern, BITS[name]):
                sys.exit("Something can see the reset value of " + name)
            print("PASS nothing sees what it holds after reset:", name, flush=True)
        if unseen(Path(tmp), *chip, CONTROL):
            sys.exit("The question about the enable bits did not fail")
        print("PASS the reset value of the enable bits matters, and the solver says so")
