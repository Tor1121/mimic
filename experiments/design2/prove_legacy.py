"""Compare one clock edge of the old and new cores on the old address space."""
import argparse
from collections import defaultdict
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

from prepare import BASE, OPTIONS, REPO, SOURCE, git, stage

ENABLE = {"crc": 0x63, "queue": 0x65, "store": 0x66, "match": 0x67, "fifth": 0x68, "rxfast": 0x69}


def cut(path):
    """Replace each DFF by a Q input and D output. Remember its aliases, edge and reset."""
    mod = json.loads(path.read_text())["modules"]["mimic_core"]
    bits = {name: port["bits"] for name, port in mod["ports"].items()}
    aliases = defaultdict(set)
    for wire, value in mod["netnames"].items():
        if not value["hide_name"]:
            for i, q in enumerate(value["bits"]):
                aliases[q].add((wire, i))
    flops = {}
    for key, cell in list(mod["cells"].items()):
        if cell["type"] not in ("$adff", "$dff"):
            continue
        p, c = cell["parameters"], cell["connections"]
        assert c["CLK"] == bits["clk"]
        if cell["type"] == "$adff":
            assert c["ARST"] == bits["rst_n"] and int(p["ARST_POLARITY"], 2) == 0
            reset = p["ARST_VALUE"][::-1]
            assert set(reset) <= {"0", "1"}
        else:
            reset = [None] * len(c["Q"])
        for q, d, value in zip(c["Q"], c["D"], reset, strict=True):
            assert q not in flops and aliases[q]
            flops[q] = (d, value, int(p["CLK_POLARITY"], 2))
        del mod["cells"][key]
    assert not mod.get("memories")
    assert not {c["type"] for c in mod["cells"].values() if "dff" in c["type"] or "latch" in c["type"]}
    return mod, flops, aliases


def pair(gold, trial):
    """Match old Q bits by shared Verilog wire names, including slices and aliases."""
    _, old, first = gold
    _, new, second = trial
    names = {alias: q for q in new for alias in second[q]}
    pairs = {}
    for q in old:
        candidate, = {names[a] for a in first[q] if a in names}
        assert old[q][1:] == new[candidate][1:] and old[q][1] is not None
        pairs[q] = candidate
    assert len(set(pairs.values())) == len(pairs) == 5380
    return pairs


def port(mod, name, direction, bits):
    assert name not in mod["ports"] and name not in mod["netnames"]
    mod["ports"][name] = {"direction": direction, "bits": bits}
    mod["netnames"][name] = {"hide_name": 0, "bits": bits, "attributes": {}}


def split(mod, flops, common):
    port(mod, "past", "input", common)
    port(mod, "future", "output", [flops[q][0] for q in common])
    # Match the whole command interface to the old SRAM. The high half
    # has independent read data. Its write mask must stay zero.
    cell = mod["cells"].pop("u_store.u_sram")
    pins = cell["connections"]
    data = pins.pop("A_DOUT")
    assert len(data) in {16, 32}
    port(mod, "memory", "input", data[:16])
    if len(data) == 32:
        port(mod, "upper", "input", data[16:])
        port(mod, "mask", "output", pins["A_BM"][16:])
        for name in ("A_BM", "A_DIN", "A_BIST_DIN", "A_BIST_BM"):
            if "BIST" in name:
                assert pins[name][16:] == ["0"] * 16
            pins[name] = pins[name][:16]
    command = [bit for key in sorted(pins) for bit in pins[key]]
    port(mod, "command", "output", command)
    return {k: len(v) for k, v in pins.items()}


def binary(bits):
    return f"{len(bits)}'b" + "".join(reversed(bits))


def make_proof(case, work):
    gold = cut(work / "base.json")
    trial = cut(work / (case + ".json"))
    a, b = gold[0], trial[0]
    pairs = pair(gold, trial)
    assert split(a, gold[1], list(pairs)) == split(b, trial[1], list(pairs.values()))
    extra = sorted(trial[1].keys() - set(pairs.values()))
    port(b, "extra", "input", extra)
    port(b, "after_extra", "output", [trial[1][q][0] for q in extra])
    feature = OPTIONS[case].get("feature", case)
    reset, mask = invariant(feature, extra, trial)
    print(case, len(pairs), "shared bits,", len(extra), "added,",
          mask.count("1"), "kept at reset values", flush=True)
    old_reset = [gold[1][q][1] for q in pairs]
    index = [list(pairs).index(q) for q in a["netnames"]["sw_addr"]["bits"]]
    assert all(old_reset[i] == "0" for i in index)
    free = [i for i, q in enumerate(extra) if trial[1][q][1] is None]
    wrapper = miter(feature, a["ports"], b["ports"], old_reset, index, reset, mask, free)
    (work / "miter.v").write_text(wrapper)
    (work / "cores.json").write_text(json.dumps({"modules": {"reference": a, "variant": b}}))


def invariant(case, extra, trial):
    """Choose extra bits that must keep their reset values on the old bus."""
    reset, mask = [], []
    # The duplicated CRC profiles can change on old writes. Only the
    # route and the auxiliary control pins need to remain inactive.
    # The fifth divider runs even with the machine stopped. Constrain
    # the controls that keep it off the pins, FIFO links and CRC.
    # Its extra status and program mask bits also read as zero.
    for q in extra:
        _, value, edge = trial[1][q]
        names = {name for name, _ in trial[2][q]}
        assert edge
        if value is None:
            assert case == "store" and "u_store.read_bank" in names
            value = "0"  # shown separately on the first rising edge in reset
        hold = True
        if case == "crc":
            hold = bool(names & {"crc_route", "u_aux_crc.vpin"})
        if case == "fifth":
            hold = bool(names & {"fifth", "sm_enable", "imem_mask", "dbg_fifth",
                                  "u_crc.owner", "g_sm[4].r_extctrl",
                                  "g_sm[4].u_sm.forced", "g_sm[4].u_sm.exec_valid",
                                  "g_sm[4].u_sm.phase", "g_sm[4].u_sm.cod_tx_flip"})
        mask.append("1" if hold else "0")
        reset.append(value)
    assert "1" in mask
    return reset, mask


def miter(case, old, new, old_reset, index, reset, mask, free):
    """Drive both combinational circuits from the same current state."""
    def address(port):
        return "{" + ", ".join(f"{port}[{i}]" for i in reversed(index)) + "}"

    hold = binary(mask)
    idle = binary(reset)
    # Use explicit ports so a shared bus response or a change on the
    # memory interface is observable even when the pads are idle.
    top = ["module check("]
    ins, ca, cb, tests, wires = [], [], [], [], []
    for name, p in new.items():
        width = len(p["bits"])
        rng = f"[{width - 1}:0]"
        if name in old:
            first = old[name]
            assert len(first["bits"]) == width and first["direction"] == p["direction"]
        if p["direction"] == "input":
            if name == "extra":
                ins += [f"input {rng} free_extra", "input hold_unused"]
                wires.append(f"wire {rng} extra = hold_unused ? "
                             f"(free_extra & ~{hold}) | ({idle} & {hold}) : free_extra;")
            else:
                ins.append(f"input {rng} {name}")
            cb.append(f".{name}({name})")
            if name in old:
                ca.append(f".{name}({name})")
        else:
            wires.append(f"wire {rng} b_{name};")
            cb.append(f".{name}(b_{name})")
            if name in old:
                wires.append(f"wire {rng} a_{name};")
                ca.append(f".{name}(a_{name})")
                tests.append(f"(a_{name} == b_{name})")
    assert old.keys() <= new.keys()
    assert new.keys() - old.keys() == (
        {"extra", "after_extra", "mask", "upper"} if case == "store" else {"extra", "after_extra"})
    cond = f"((extra & {hold}) == ({idle} & {hold}))"
    tests += [f"((b_after_extra & {hold}) == ({idle} & {hold}))", f"({address('a_future')} <= 7'h62)"]
    if case == "store":
        tests.append("(b_mask == 0)")
    ins.extend(["output allowed", "output same", "output witness", "output base_ok"])
    top += [",\n".join(ins) + ");", *wires, "reference a(" + ", ".join(ca) + ");",
            "variant b(" + ", ".join(cb) + ");",
            f"assign allowed = rst_n && h_addr <= 7'h62 && {address('past')} <= 7'h62 && {cond};",
            "assign same = " + " &&\n".join(tests) + ";",
            "assign witness = !hold_unused && rst_n && h_we && !h_re &&",
            f"                 h_addr == 7'h{ENABLE[case]:x} && h_wdata == 1 &&",
            f"                 past == {binary(old_reset)} && extra == {idle};"]
    if case == "store":
        pos, = free
        reset_mask = binary(["0" if i == pos else "1" for i in range(len(reset))])
        top.append(f"assign base_ok = rst_n || (extra & {reset_mask}) != ({idle} & {reset_mask})"
                   f" || !b_after_extra[{pos}];")
    else:
        top.append("assign base_ok = 1;")
    return "\n".join(top + ["endmodule", ""])


def run(work, program):
    result = subprocess.run(["yosys", "-Q", "-p", program], cwd=work, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if result.returncode != 0:
        print(result.stdout[-4000:], file=sys.stderr)
        result.check_returncode()


def extract(work, name, tree):
    """Read only the identified source tree. The experiment can have its own include file."""
    folder = work / name
    folder.mkdir()
    for filename in git(REPO, "ls-tree", "--name-only", tree).splitlines():
        if filename.endswith((".v", ".vh")):
            data = subprocess.check_output(["git", "show", f"{tree}:{filename}"], cwd=REPO)
            (folder / filename).write_bytes(data)
    width = 32 if name == "store" else 16
    macro = f"RM_IHPSG13_1P_1024x{width}_c2_bm_bist.v"
    run(work, f"""
        read_verilog -lib {name}/{macro}
        read_verilog -DMIMIC_SRAM_MACRO -I{name} {name}/mimic_*.v
        chparam -set LATCH 0 mimic_core
        hierarchy -check -top mimic_core
        proc
        flatten
        memory_map
        opt_clean
        dffunmap
        check -assert
        write_json {name}.json
    """)


def prove(case, work, *, direct=False):
    with patch.dict(os.environ, GIT_INDEX_FILE=str(work / "index")):
        git(REPO, "read-tree", BASE)
        tree = stage(REPO, case)
    checked = tree
    if case == "crcseed" and not direct:
        # Local equivalence covers every input, even with the feature on.
        # Use it twice to reduce induction to the unchanged surrounding core.
        from prove_seed import prove as compare_units
        with tempfile.TemporaryDirectory(dir=work) as tmp:
            checked, revised = compare_units(Path(tmp))
        assert revised == tree
        print(case, tree, "both CRCs interchangeable with", checked, flush=True)
    extract(work, case, checked)
    make_proof(case, work)
    for fill in ("zero", "one"):
        # Show a write of one to the new address breaks the relation.
        # Then substitute the induction hypothesis for the selected bits.
        # Check the old address range has at least one legal input and
        # that every such input preserves the relation on the next edge.
        run(work, f"""
            read_json cores.json
            read_verilog miter.v
            hierarchy -check -top check
            proc
            flatten
            check -assert
            setundef -{fill}
            opt -full
            sat -prove base_ok 1 -verify
            sat -set witness 1 -prove same 1 -falsify
            cd check
            delete -input w:hold_unused
            connect -set hold_unused 1'b1
            cd ..
            opt -full
            check -assert
            sat -prove allowed 0 -falsify
            sat -set allowed 1 -prove same 1 -verify
        """)
        print(case, tree, fill, "reset, negative control, satisfiability and induction passed", flush=True)
    (work / (case + ".json")).unlink()


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Run with Python assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("feature", choices=[*OPTIONS, "all"])
    parser.add_argument("--direct", action="store_true", help="Use a single whole-core proof for crcseed")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        assert git(REPO, "rev-parse", BASE + ":src") == SOURCE
        extract(work, "base", SOURCE)
        for case in OPTIONS if args.feature == "all" else [args.feature]:
            prove(case, work, direct=args.direct)
