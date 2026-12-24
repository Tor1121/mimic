#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Check whether a changed initial IRQ index can matter after a valid mode change."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import tempfile

from source import BASE, E1, require, sha, snapshot
from campaign import save
from silent import cut, dff, instantiated, netlist, wires, yosys

INDEX = 80
SCRIPT = """
    read_json cut.json
    read_verilog pair.v
    hierarchy -check -top pair
    proc
    flatten
    check -assert
    opt -full
    sat -set legal 1 -set measuring 1 -prove different 0 -falsify
    sat -set legal 0 -set restart 0 -prove same 1 -falsify
    sat -set legal 1 -prove same 1 -prove preserved 1 -verify
    sat -set safe_change 1 -prove phase_clear 1 -verify
"""
NEGATIVE = "SAT proof finished - model found: FAIL!"
POSITIVE = "SAT proof finished - no model found: SUCCESS!"
EXPECT = [NEGATIVE, NEGATIVE, POSITIVE, POSITIVE]


def header(edit, cells):
    return {"source": E1, "cells": cells, "index": INDEX, "edit": edit.label,
            "mutant_sha256": edit.digest,
            "code": {f: sha((BASE / f).read_bytes())
                     for f in ("silent.py", "campaign.py", "inventory.py",
                               "e1/source.py", "e1/invariant.py")}}


def structural(gold, changed, top):
    core, machines = instantiated(changed, top)
    for i, key in enumerate(machines):
        sm = changed[key]
        pins = changed[core]["cells"][f"g_sm[{i}].u_sm"]["connections"]
        for port in ("rst_n", "clk"):
            require(pins[port] == wires(changed[core], port), "wrong SM clock or reset")
        require(pins["pio_options"][2] == wires(changed[core], "pio_compat")[6],
                "wrong mode connection")
        phase = dff(sm, "phase")["ARST_VALUE"]
        require(phase == "0", "wait must start disarmed")
        pre = dff(gold[key], "wait_index")
        post = dff(sm, "wait_index")
        require((pre["ARST_VALUE"], post["ARST_VALUE"]) == ("000", "001"),
                "unexpected reset bits")
        post["ARST_VALUE"] = pre["ARST_VALUE"]
    require(changed == gold, "other changes in the full elaboration")
    return machines


def pair(gold, key):
    # Since the full elaborations were identical except for the one
    # asynchronous reset value, use two copies of the same transition
    # logic. The two saved indices can be *arbitrarily* different.
    mod, shared, free = cut(gold, key, ["wait_index"])
    require(len(mod["ports"]["d3private"]["bits"]) == 3, "index width")
    phase = shared.index(wires(mod, "phase")[0])
    forced = shared.index(wires(mod, "forced")[0])
    ports, outputs, comparisons = [], [], []
    instances = ([], [])
    for name, port in mod["ports"].items():
        n = len(port["bits"])
        if port["direction"] == "input":
            if name == "d3private":
                for i, args in enumerate(instances):
                    ports.append(f"input [{n-1}:0] idx{i}")
                    args.append(f".{name}(idx{i})")
            else:
                ports.append(f"input [{n-1}:0] {name}")
                for args in instances:
                    args.append(f".{name}({name})")
        else:
            require(port["direction"] == "output", "unexpected port")
            for i, args in enumerate(instances):
                outputs.append(f"wire [{n-1}:0] v{i}_{name};")
                args.append(f".{name}(v{i}_{name})")
            if name != "d3later":
                comparisons.append(f"(v0_{name} == v1_{name})")
    ports.extend("output " + p for p in (
        "different", "measuring", "legal", "same", "preserved", "safe_change", "phase_clear"))
    pair_text = "\n".join([
        "module pair(" + ",\n".join(ports) + ");", *outputs,
        "cut a(" + ", ".join(instances[0]) + ");",
        "cut b(" + ", ".join(instances[1]) + ");",
        "assign different = idx0 != idx1;",
        "assign measuring = pio_options[2];",
        f"assign legal = !measuring || !d3state[{phase}] || !different;",
        "assign same = " + " &&\n".join(comparisons) + ";",
        f"assign phase_clear = !v0_d3next[{phase}] && !v1_d3next[{phase}];",
        "assign preserved = !measuring || phase_clear || (v0_d3later == v1_d3later);",
        f"assign safe_change = restart || (!en && !d3state[{forced}] && !d3state[{phase}]);",
        "endmodule", ""])
    cut_text = json.dumps({"modules": {"cut": mod}})
    return pair_text, cut_text, {"shared": len(shared), "private": 3, "free": free}


def prove(gold, key, sm, out, log):
    design, model, fields = pair(gold, key)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        path = Path(tmp)
        (path / "pair.v").write_text(design)
        (path / "cut.json").write_text(model)
        try:
            result = yosys(path, log, f"sm{sm}", SCRIPT)
            marks = [s.strip() for s in result.splitlines() if "SAT proof finished" in s]
            require(marks == EXPECT, f"proof or controls missing for SM{sm}")
        except Exception:
            for name in ("pair.v", "cut.json"):
                shutil.copyfile(path / name, out / name)
            raise
    with log.open("a") as f:
        for line in marks:
            print("E1SAT", sm, line, file=f)
    return {**fields, "terminals": marks}


def run(out, cells):
    if hasattr(os, "sched_setaffinity"):
        os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    os.environ["OMP_NUM_THREADS"] = "1"
    out.mkdir(exist_ok=False, parents=True)
    os.environ["TMPDIR"] = tempfile.tempdir = str(out)
    log = out / "proof.log"
    with snapshot() as (root, gen, edits, _):
        edit = edits[INDEX]
        require(edit.name == "mimic_sm.v" and edit.line == 789, "changed reset site")
        top = Path(gen.SHELL[-1]).stem
        print("Elaborating E1 and edit", INDEX, "cells" if cells else "plain", flush=True)
        gold = netlist(root / "src", gen, cells, log)
        with tempfile.TemporaryDirectory(dir=out) as tmp:
            src = edit.plant(gen, tmp)
            changed = netlist(src, gen, cells, log)
            try:
                machines = structural(gold, changed, top)
            except Exception:
                shutil.copyfile(root / "src/exact.json", out / "reference.json")
                shutil.copyfile(src / "exact.json", out / "changed.json")
                raise
            del changed
        print("Only IRQ index reset differs, all four machines", flush=True)
        checks = []
        for i, key in enumerate(machines):
            print("Proving SM", i, flush=True)
            checks.append(prove(gold, key, i, out, log))
        save(out / "proof.json", {**header(edit, cells), "machines": checks})
    print("PASS 1 structural comparison, 8 SAT proofs, 8 expected counterexamples")


def raw(folder):
    log = (folder / "proof.log").read_text()
    steps = re.findall(r"^=== (\S+) exit=(\S+) wall=", log, re.M)
    require(steps == [(n, "0") for n in ("elaborate", "elaborate", "sm0", "sm1", "sm2", "sm3")],
            "proof steps missing or failed")
    markers = [line for line in log.splitlines() if line.startswith("E1SAT ")]
    require(markers == [f"E1SAT {sm} {line}" for sm in range(4) for line in EXPECT],
            "SAT markers missing or out of order")
    return json.loads((folder / "proof.json").read_bytes())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cells", action="store_true")
    args = parser.parse_args()
    run(args.output.resolve(), args.cells)
