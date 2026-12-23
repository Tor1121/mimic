# SPDX-License-Identifier: Apache-2.0
"""Compare E1 and E2 at the storage pins used in the chip, including gated clocks."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from prove import comparison_files, check_comparison, port, run


HERE = Path(__file__).resolve().parent
LATCH = "sg13cmos5l_dlhrq_1"
GATE = "sg13cmos5l_lgcp_1"
LIB = "34163f3e7de9f854afac57332ba06f1739b78e7ac35660a8a5ddd39c570124ad"
MACRO = "RM_IHPSG13_1P_1024x16_c2_bm_bist"


def extract(work, name, tree):
    """Read the two trees directly, including the original CRC on the E1 side."""
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=HERE.parents[1])
    folder = work / name
    folder.mkdir()
    for f in git("ls-tree", "--name-only", tree).decode().splitlines():
        if f.endswith((".v", ".vh")):
            (folder / f).write_bytes(git("show", tree + ":" + f))
    run(work, f"""
        read_liberty -lib cells.lib
        read_verilog -lib {name}/{MACRO}.v
        read_verilog -DMIMIC_SRAM_MACRO -DMIMIC_IHP_CELLS -I{name} {name}/mimic_*.v
        chparam -set LATCH 1 mimic_core
        hierarchy -check -top mimic_core
        proc
        flatten
        memory_map
        opt_clean
        dffunmap
        check -assert
        write_json {name}.json
    """)


def remove(mod, kind):
    cells = mod["cells"]
    return {name: cells.pop(name) for name in sorted(cells) if cells[name]["type"] == kind}


def one(cell, output, *inputs):
    pins = cell["connections"]
    assert all(len(bits) == 1 for bits in pins.values())
    assert cell["port_directions"] == {output: "output", **dict.fromkeys(inputs, "input")}
    assert set(pins) == {output, *inputs}
    return {key: bits[0] for key, bits in pins.items()}


def storage(path, dual):
    mod = json.loads(path.read_bytes())["modules"]["mimic_core"]
    clk, = mod["ports"]["clk"]["bits"]
    reset, = mod["ports"]["rst_n"]["bits"]
    aliases = defaultdict(set)
    for name, wire in mod["netnames"].items():
        if not wire["hide_name"]:
            for i, q in enumerate(wire["bits"]):
                aliases[q].add((name, i))
    # An arbitrary common GCLK on each pair. Compare every CLK and GATE
    # drive. Make the identity of the clock part of each flop's signature.
    gates = remove(mod, GATE)
    assert len(gates) == 40
    clocks = {clk: "clk"}
    enables = []
    for name, cell in gates.items():
        p = one(cell, "GCLK", "CLK", "GATE")
        assert p["CLK"] == clk and p["GCLK"] not in clocks
        clocks[p["GCLK"]] = name
        enables.append(p["GATE"])
    port(mod, "gate_enable", "output", enables)
    port(mod, "gated_clk", "input", list(clocks)[1:])

    state = {}
    for cell in remove(mod, "$adff").values():
        p, c = cell["parameters"], cell["connections"]
        assert set(c) == {"CLK", "ARST", "D", "Q"}
        assert c["ARST"] == [reset] and int(p["ARST_POLARITY"], 2) == 0
        clock, = c["CLK"]
        edge = int(p["CLK_POLARITY"], 2)
        assert edge in (0, 1)
        for q, d, r in zip(c["Q"], c["D"], p["ARST_VALUE"][::-1], strict=True):
            assert r in "01" and q not in state and aliases[q]
            state[q] = (d, r, ("flop", clocks[clock], edge))
    assert len(state) == (2706 if dual else 2664)
    assert sum(edge == 0 for _, _, (_, _, edge) in state.values()) == 1
    assert Counter(n for _, _, (_, n, _) in state.values() if n != "clk") == dict.fromkeys(gates, 32)

    # Each same-named latch contributes its Q to the shared state and D to
    # the compared pins. No clock-edge approximation for a transparent cell.
    latches = remove(mod, LATCH)
    assert len(latches) == (3161 if dual else 2963)
    drives = {}
    for name, cell in latches.items():
        p = one(cell, "Q", "D", "GATE", "RESET_B")
        q = p["Q"]
        assert p["RESET_B"] == reset and q not in state and isinstance(q, int)
        aliases[q] = {("latch:" + name, 0)}
        state[q] = (p["D"], "0", ("latch", name))
        drives[name] = (p["D"], p["GATE"])
    primary = [name for name in latches if name.startswith("u_crc.")]
    extra = [name for name in latches if name.startswith("u_aux_crc.")]
    assert len(primary) == 198 and len(extra) == 198 * dual
    shared = [name for name in latches if name not in extra]
    port(mod, "latch_enable", "output", [drives[name][1] for name in shared])
    copy = [name.replace("u_crc.", "u_aux_crc.", 1) for name in primary] if dual else primary
    if dual:
        assert copy == extra
    port(mod, "profile_pins", "output", [pin for name in copy for pin in drives[name]])
    assert not mod.get("memories") and mod["cells"]["u_store.u_sram"]["type"] == MACRO
    for cell in mod["cells"].values():
        kind = cell["type"]
        assert kind == MACRO or (kind.startswith("$") and "latch" not in kind and "ff" not in kind)
    print(path.stem, len(state)-len(latches), "flops,", len(latches), "latches, 40 clock gates", flush=True)
    return (mod, state, aliases), (list(gates), shared)


def swapped(work, name, reset):
    """Exchange two observed pin connections on the E2 side and demand a mismatch."""
    data = json.loads((work / "cores.json").read_bytes())
    mod = data["modules"]["variant"]
    drive = mod["ports"][name]["bits"]
    i = next(i for i in range(1, len(drive)) if drive[i] != drive[0])
    drive[0], drive[i] = drive[i], drive[0]
    mod["netnames"][name]["bits"] = drive
    (work / "swap.json").write_text(json.dumps(data))
    from_reset = ""
    if name == "gate_enable":
        assert i == 1
        # Write a word to the first TX FIFO on the first active core cycle.
        # Leave the pads, instruction reads and RAM data arbitrary.
        from_reset = f"""
            sat -set rst_n 1 -set h_we 1 -set h_re 0 -set h_addr 38 -set h_wdata 1 \
                -set clk 0 -set gated_clk 0 -set past {reset} -set free_state 0 \
                -prove legal 1 -prove same 0 -verify
        """
    run(work, f"""
        read_json swap.json
        read_verilog off.v
        hierarchy -check -top check
        proc
        flatten
        check -assert
        setundef -zero
        opt -full
        sat -set legal 1 -prove same 1 -falsify
        {from_reset}
    """)
    print(name, "swap", 0, i, "detected with the route off", flush=True)
    if from_reset:
        print("First write 0x26 = 1 after reset detects the gate swap", flush=True)


def feedback(mod):
    """Compare both combinational CRC results as well as their consumers for all results."""
    targets = []
    for name in ("ok", "send_bit"):
        bit, = mod["netnames"]["u_crc." + name]["bits"]
        assert mod["netnames"]["crc_" + name]["bits"] == [bit]
        targets.append(bit)
    assert len(set(targets)) == 2 and all(isinstance(x, int) for x in targets)
    all_bits = {q for w in mod["netnames"].values() for q in w["bits"] if isinstance(q, int)}
    first = max(all_bits) + 1
    drivers = {v: first + i for i, v in enumerate(targets)}
    found = set()
    for cell in mod["cells"].values():
        for pin, bits in cell["connections"].items():
            if cell["port_directions"][pin] == "output":
                for i, b in enumerate(bits):
                    if b in drivers:
                        assert b not in found
                        found.add(b)
                        bits[i] = drivers[b]
    assert found == set(targets)
    port(mod, "crc_responses", "input", targets)
    port(mod, "driven_crc", "output", list(drivers.values()))


def assemble(work, out, *, separate=False):
    a, left = storage(work / "e1.json", False)
    b, right = storage(work / "base.json", True)
    assert left == right
    if separate:
        feedback(a[0])
        feedback(b[0])
        print("Comparing both primary CRC results and all consumers for arbitrary results", flush=True)
    return comparison_files(out, a, b)


def compare(work, direct=False):
    # Keep the activation, return and mutation witnesses on connected cores.
    # Only the universal equality claim needs the two additional cuts.
    reset = assemble(work, work)
    off = None
    if not direct:
        off = work / "consumers"
        off.mkdir()
        other_reset = assemble(work, off, separate=True)
        assert reset == other_reset
    check_comparison(work, off=off)
    for name in ("latch_enable", "gate_enable"):
        swapped(work, name, reset)


def prove(work, direct=False):
    library = (Path(os.environ["PDK_ROOT"]) / "ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lib"
               / "sg13cmos5l_stdcell_typ_1p20V_25C.lib").read_bytes()
    assert hashlib.sha256(library).hexdigest() == LIB
    print("cell pins", LIB, flush=True)
    (work / "cells.lib").write_bytes(library)
    identity = json.loads((HERE / "identity.json").read_bytes())
    for name, tree in (("e1", identity["parent"]), ("base", identity["src"])):
        print(name, tree, flush=True)
        extract(work, name, tree)
    compare(work, direct)


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Run with assertions enabled")
    parser = argparse.ArgumentParser()
    parser.add_argument("--direct", action="store_true",
                        help="keep the primary CRC connected in the universal equality proof")
    args = parser.parse_args()
    with TemporaryDirectory() as folder:
        prove(Path(folder), args.direct)
