#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Structural checks and inductive relations for seven quiet reset and header edits."""
import argparse
import copy
import json
import os
from pathlib import Path
import shutil
import tempfile

from campaign import invoke, save
from inventory import D2, HERE, require, sha, snapshot

# IDs are checked against exact line, net and changed reset bit, and the full
# resulting netlist is compared. No hardware macros need functional models.
RESET = {27: ("input_stage", 578), 136: ("held_valid", 675), 137: ("held_data", 676),
         138: ("held_dir", 677), 139: ("held_set", 678)}
UNUSED = {49: 167, 50: 168}
MACRO = "RM_IHPSG13_1P_1024x16_c2_bm_bist.v"
LIBRARY = """module sg13cmos5l_lgcp_1(input CLK, input GATE, output GCLK); endmodule
module sg13cmos5l_dlhrq_1(input D, input GATE, input RESET_B, output Q); endmodule
"""


def yosys(folder, log, task, script):
    commands = "; ".join(s.strip() for s in script.splitlines() if s.strip())
    quiet = "-q" if task == "elaborate" else "-Q"
    code, output = invoke(["yosys", quiet, "-p", commands], folder, log, task)
    require(code == 0 and "ERROR:" not in output, f"Yosys failed at {task}, see {log}")
    return output


def netlist(src, gen, cells, log):
    extra = ""
    if cells:
        (src / "gates.v").write_text(LIBRARY)
        extra = f"read_verilog -lib gates.v {MACRO}"
    flags = "-DMIMIC_SRAM_MACRO -DMIMIC_IHP_CELLS" if cells else ""
    names = " ".join(gen.CORE + gen.SHELL)
    yosys(src, log, "elaborate", f"""
        {extra}
        read_verilog -defer {flags} {names}
        hierarchy -check -top {Path(gen.SHELL[-1]).stem}
        proc
        opt_clean
        dffunmap
        check -assert
        write_json exact.json
    """)
    return json.loads((src / "exact.json").read_bytes())["modules"]


def instantiated(modules, top):
    core = modules[top]["cells"]["u_core"]["type"]
    machines = [modules[core]["cells"][f"g_sm[{i}].u_sm"]["type"] for i in range(4)]
    require(len(set(machines)) == 4, "expected all four SM parameter sets")
    return core, machines


def wires(mod, name):
    return mod["netnames"][name]["bits"]


def dff(mod, wire):
    q = wires(mod, wire)
    cell, = [c for c in mod["cells"].values()
             if c["type"] == "$adff" and c["connections"]["Q"] == q]
    pins, params = cell["connections"], cell["parameters"]
    require(pins["CLK"] == wires(mod, "clk") and pins["ARST"] == wires(mod, "rst_n")
            and int(params["CLK_POLARITY"], 2) == 1 and int(params["ARST_POLARITY"], 2) == 0,
            f"unexpected clock/reset on {wire}")
    return params


def structural(gold, edited, top, edit):
    index = edit.index
    core, machines = instantiated(edited, top)
    changed = []
    if index in UNUSED:
        require(edit.line == UNUSED[index] and edit.name == "mimic_regs.vh", "wrong mask")
    else:
        wire, line = RESET[index]
        require(edit.line == line, "wrong reset edit")
        for key in [core] if wire == "input_stage" else machines:
            before = dff(gold[key], wire)["ARST_VALUE"]
            params = dff(edited[key], wire)
            require(int(before, 2) == 0 and int(params["ARST_VALUE"], 2) == 1,
                    f"unexpected reset difference {wire}")
            params["ARST_VALUE"] = before
            changed.append(wire)
    # No removal of source attributes, anonymous wires, parameters or logic.
    require(gold == edited, f"additional differences in {index}")
    return {"mutant_sha256": edit.digest, "reset_differences": changed}


def port(mod, name, direction, bits):
    require(bits and name not in mod["ports"] and name not in mod["netnames"], name)
    mod["ports"][name] = {"direction": direction, "bits": bits}
    mod["netnames"][name] = {"hide_name": 0, "bits": bits, "attributes": {}}


def cut(modules, key, private):
    mod = copy.deepcopy(modules[key])
    mod["attributes"].pop("top", None)
    require(not mod.get("memories"), "uncut memory")
    inputs, outputs, flops = [], [], {}
    for name, cell in list(mod["cells"].items()):
        kind, conn = cell["type"], cell["connections"]
        if kind in modules:
            # Give corresponding submodules identical but otherwise
            # arbitrary outputs. Every input to every submodule must agree.
            for pin in sorted(conn):
                direction = cell["port_directions"][pin]
                require(direction in ("input", "output"), "unexpected inout")
                (inputs if direction == "output" else outputs).extend(conn[pin])
        elif kind in ("$adff", "$dff"):
            params = cell["parameters"]
            require(int(params["CLK_POLARITY"], 2) == 1, "unexpected clock edge")
            outputs.extend(conn["CLK"])
            if kind == "$adff":
                outputs.extend(conn["ARST"])
            for q, d in zip(conn["Q"], conn["D"], strict=True):
                require(q not in flops, "duplicate Q")
                flops[q] = d
        else:
            require(kind.startswith("$") and
                    not any(s in kind for s in ("ff", "latch", "mem", "anyseq", "anyconst")),
                    f"unknown stateful primitive {kind}")
            continue
        del mod["cells"][name]
    require(len(inputs) == len(set(inputs)) and all(isinstance(q, int) for q in inputs),
            "child outputs merged")
    private_q = [q for name in private for q in wires(mod, name)]
    shared = [q for q in flops if q not in private_q]
    require(len(private_q) + len(shared) == len(flops), "incomplete cut")
    if inputs:
        port(mod, "d3child", "input", inputs)
    port(mod, "d3commands", "output", outputs)
    port(mod, "d3state", "input", shared)
    port(mod, "d3next", "output", [flops[q] for q in shared])
    port(mod, "d3private", "input", private_q)
    port(mod, "d3later", "output", [flops[q] for q in private_q])
    # Free all literal x values separately. The two copies get the same
    # choice at each site. Never create an input to an existing driven bit.
    groups = [obj["bits"] for key in ("netnames", "ports") for obj in mod[key].values()]
    groups.extend(bits for cell in mod["cells"].values() for bits in cell["connections"].values())
    highest = max(bit for bits in groups for bit in bits if isinstance(bit, int))
    fresh = []

    def replace(bits):
        for pos, bit in enumerate(bits):
            if bit in ("x", "z"):
                fresh.append(highest + 1 + len(fresh))
                bits[pos] = fresh[-1]

    for cell in mod["cells"].values():
        for pin, bits in cell["connections"].items():
            if cell["port_directions"][pin] == "input":
                replace(bits)
    for name, item in mod["ports"].items():
        if item["direction"] == "output":
            replace(item["bits"])
            mod["netnames"][name]["bits"] = item["bits"]
    if fresh:
        port(mod, "d3free", "input", fresh)
    return mod, shared, len(fresh)


def comparison(modules, key, relation, folder, log):
    private = {"sample": ["input_stage"], "valid": ["held_valid"],
               "payload": ["held_data", "held_dir", "held_set"]}[relation]
    mod, shared, unknowns = cut(modules, key, private)
    # Require equality of all the data and commands even when a downstream
    # consumer ignores a value. Only d3later has a conditional relation.
    ports, wires_out, tests = [], [], []
    calls = [[], []]
    for name, desc in mod["ports"].items():
        n = len(desc["bits"])
        if desc["direction"] == "input":
            if name == "d3private":
                for i in (0, 1):
                    ports.append(f"input [{n-1}:0] variant{i}")
                    calls[i].append(f".{name}(variant{i})")
            else:
                ports.append(f"input [{n-1}:0] {name}")
                for call in calls:
                    call.append(f".{name}({name})")
        else:
            require(desc["direction"] == "output", name)
            for i in (0, 1):
                wires_out.append(f"wire [{n-1}:0] u{i}_{name};")
                calls[i].append(f".{name}(u{i}_{name})")
            if name != "d3later":
                tests.append(f"(u0_{name} == u1_{name})")
    if relation == "sample":
        guard = f"!d3state[{shared.index(wires(mod, 'pio_compat')[4])}]"
    elif relation == "valid":
        guard = "!cfg_execctrl[17]"
    else:
        valid = shared.index(wires(mod, "held_valid")[0])
        guard = f"!d3state[{valid}]"
    next_ok = "u0_d3later == u1_d3later"
    if relation == "payload":
        next_ok = f"(!u0_d3next[{valid}]) || ({next_ok})"
    ports.extend(["output invariant", "output different", "output same", "output next_ok"])
    lines = ["module pair(" + ",\n".join(ports) + ");", *wires_out,
             "cut a(" + ", ".join(calls[0]) + ");",
             "cut b(" + ", ".join(calls[1]) + ");",
             f"assign invariant = {guard};",
             "assign different = variant0 != variant1;",
             "assign same = " + " &&\n".join(tests) + ";",
             f"assign next_ok = {next_ok};", "endmodule"]
    (folder / "pair.v").write_text("\n".join(lines) + "\n")
    (folder / "cut.json").write_text(json.dumps({"modules": {"cut": mod}}))
    result = yosys(folder, log, relation, """
        read_json cut.json
        read_verilog pair.v
        hierarchy -check -top pair
        proc
        flatten
        check -assert
        opt -full
        sat -set invariant 1 -prove different 0 -falsify
        sat -set invariant 0 -prove same 1 -falsify
        sat -set invariant 1 -prove same 1 -prove next_ok 1 -verify
    """)
    markers = [line.strip() for line in result.splitlines() if "SAT proof finished" in line]
    require(len(markers) == 3, "missing proof or controls")
    with log.open("a") as stream:
        for marker in markers:
            print("D3SAT", relation, marker, file=stream)
    return {"shared": len(shared), "private": len(mod["ports"]["d3private"]["bits"]),
            "free_undefined": unknowns, "sat_pass": 1, "negative_controls": 2}


def guards(modules, top):
    # Structural reset bases. PIO_COMPAT and every sticky control start
    # cleared, before any requested mode change can become visible.
    core, machines = instantiated(modules, top)
    c = modules[core]
    require(int(dff(c, "pio_compat")["ARST_VALUE"], 2) == 0, "input stage enabled at reset")
    for i, key in enumerate(machines):
        pins = c["cells"][f"g_sm[{i}].u_sm"]["connections"]
        for signal in ("clk", "rst_n"):
            require(pins[signal] == wires(c, signal), f"unexpected SM {signal}")
        pin = pins["cfg_execctrl"][17]
        mode = f"g_output_mode[{i}].mode"
        require(pin == wires(c, mode)[0], "wrong sticky connection")
        require(int(dff(c, mode)["ARST_VALUE"], 2) == 0, "sticky at reset")
        require(int(dff(modules[key], "held_valid")["ARST_VALUE"], 2) == 0,
                "saved data valid at reset")
    return core, machines


def run(out, cells):
    out.mkdir(exist_ok=False, parents=True)
    os.environ["TMPDIR"] = tempfile.tempdir = str(out)
    log = out / "proof.log"
    with snapshot() as (root, gen, edits):
        top = Path(gen.SHELL[-1]).stem
        print("Elaborating D2", "cells" if cells else "plain", flush=True)
        gold = netlist(root / "src", gen, cells, log)
        shutil.copyfile(root / "src" / "exact.json", out / "reference.json")
        core, machines = guards(gold, top)
        results = {"source": D2, "cells": cells, "edits": {}, "checks": {},
                   "harness": sha((HERE / "silent.py").read_bytes())}
        for key, relation in [(core, "sample"), *((k, r) for k in machines for r in ("valid", "payload"))]:
            tag = ("core" if key == core else "sm" + str(machines.index(key))) + "-" + relation
            print(tag, flush=True)
            with tempfile.TemporaryDirectory(dir=out) as folder:
                try:
                    results["checks"][tag] = comparison(gold, key, relation, Path(folder), log)
                except Exception:
                    for path in Path(folder).iterdir():
                        if path.name in ("cut.json", "pair.v"):
                            shutil.copyfile(path, out / path.name)
                    raise
        for i in sorted([*RESET, *UNUSED]):
            print(i, edits[i].label, flush=True)
            with tempfile.TemporaryDirectory(dir=out) as folder:
                src = edits[i].plant(gen, folder)
                candidate = netlist(src, gen, cells, log)
                try:
                    results["edits"][i] = structural(gold, candidate, top, edits[i])
                except Exception:
                    shutil.copyfile(src / "exact.json", out / "failed.json")
                    raise
        save(out / "proof.json", results)
        print("PASS", len(results["checks"]), "relational proofs, 7 exact comparisons", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cells", action="store_true")
    args = parser.parse_args()
    run(args.output.resolve(), args.cells)
