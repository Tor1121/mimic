# SPDX-License-Identifier: Apache-2.0
"""Whole-core induction against E1 with only the auxiliary route disabled."""
import json
import os
import subprocess
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "design3"))
from prove_off import binary, cut, extract, match, port, run, separate_instructions, spec, split

from prove_seed import extract_crc


def substitute(work, old, new):
    """First prove the revised unit for arbitrary inputs and state, then
    use the same implementation in both cores to simplify the large SAT job.
    """
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=Path(__file__).resolve().parents[2],
                                       env=dict(os.environ, GIT_INDEX_FILE=str(work / "index")),
                                       text=True).strip()

    git("read-tree", old)
    git("update-index", "--cacheinfo", "100644", git("rev-parse", new + ":mimic_crc.v"), "mimic_crc.v")
    intermediate = git("write-tree")
    assert git("diff", "--name-only", old, intermediate) == "mimic_crc.v"
    assert git("show", intermediate + ":mimic_core.v").count("mimic_crc #(.N_SM(N_SM), .LATCH(LATCH))") == 1

    before = extract_crc(work, "original", old)
    after = extract_crc(work, "revised", intermediate)
    pairs = match(before, after)
    assert set(pairs.values()) == set(after[1]) and len(pairs) == 236
    for (module, state, _), bits in [(before, list(pairs)), (after, list(pairs.values()))]:
        port(module, "past", "input", bits)
        port(module, "future", "output", [state[q][0] for q in bits])
    (work / "units.json").write_text(json.dumps({"modules": {"a": before[0], "b": after[0]}}))
    for fill in ("zero", "one"):
        run(work, f"""
            read_json units.json
            miter -equiv -flatten a b compare
            hierarchy -check -top compare
            check -assert
            setundef -{fill}
            opt -full
            sat -prove trigger 0 -verify
        """)
        print(fill, "all CRC outputs and 236 next-state bits matched", flush=True)

    return intermediate


def build(work):
    gold, trial = [cut(work / (k + ".json")) for k in ("parent", "trial")]
    comparison_files(work, gold, trial)


def comparison_files(work, gold, trial):
    a, b = gold[0], trial[0]
    pairs = match(gold, trial)
    assert split(a, gold[1], list(pairs)) == split(b, trial[1], list(pairs.values()))
    separate_instructions(a)
    separate_instructions(b)
    assert a["ports"].keys() == b["ports"].keys()
    extra = sorted(trial[1].keys() - set(pairs.values()))
    route = b["netnames"]["crc_route"]["bits"]
    vpin = b["netnames"]["u_aux_crc.vpin"]["bits"]
    assert len(route) == 4 and len(vpin) == 3
    controls = route + [vpin[0]]
    assert len(set(controls)) == 5 and set(controls) <= set(extra)
    activating = "(h_addr == 7'h63 && |h_wdata[3:0])"
    assert all(trial[1][q][1] == "0" for q in controls)
    assert all(trial[1][q][1] == "0" for q in extra)
    old_reset = [gold[1][q][1] for q in pairs]
    print(len(pairs), "shared bits,", len(extra), "added,", len(controls),
          "off controls, other extra bits unrestricted", flush=True)
    check = []
    inputs, wires, ref, rev = [], [], [], []
    for name, p in a["ports"].items():
        other = b["ports"][name]
        width = len(p["bits"])
        assert len(other["bits"]) == width and other["direction"] == p["direction"]
        if p["direction"] == "input":
            inputs.append(f"input [{width-1}:0] {name}")
            ref.append(f".{name}({name})")
            rev.append(f".{name}({name})")
        else:
            wires.append(f"wire [{width-1}:0] old_{name}, new_{name};")
            ref.append(f".{name}(old_{name})")
            rev.append(f".{name}(new_{name})")
            check.append(f"(old_{name} == new_{name})")
    port(b, "extra", "input", extra)
    port(b, "ctrl_next", "output", [trial[1][q][0] for q in controls])
    inputs += [f"input [{len(extra)-1}:0] extra", "output legal", "output off",
               "output guarded", "output safe_next", "output reenter",
               "output same", "output invariant", "output enable_from_reset"]
    # A zero route must imply auxiliary EN is low. SEND, SET, previous
    # remainder, previous owner and all copy registers may be arbitrary.
    old_pins = ", ".join(f"extra[{extra.index(q)}]" for q in reversed(controls))
    wires += [f"wire [4:0] ctrl = {{{old_pins}}};", "wire [4:0] ctrl_next;"]
    rev.extend([".extra(extra)", ".ctrl_next(ctrl_next)"])
    top = ["module check(", ",\n".join(inputs) + ");", *wires,
           "reference a(" + ", ".join(ref) + ");",
           "variant b(" + ", ".join(rev) + ");",
           "assign off = rst_n && (ctrl == 0);",
           f"assign legal = off && !(h_we && ({activating}));",
           "assign guarded = rst_n && (|ctrl[3:0] || !ctrl[4]);",
           "assign safe_next = |ctrl_next[3:0] || !ctrl_next[4];",
           "assign reenter = rst_n && |ctrl[3:0] && h_we && !h_re && h_addr == 7'h63",
           f"    && h_wdata == 0 && ctrl_next == 0 && extra[{extra.index(vpin[2])}];",
           "assign same = " + " &&\n".join(check) + ";",
           "assign invariant = ctrl_next == 0;",
           f"assign enable_from_reset = rst_n && h_we && !h_re && ({activating}) &&",
           f"    h_wdata == 1 && past == {binary(old_reset)} && extra == 0;", "endmodule"]
    (work / "check.v").write_text("\n".join(top) + "\n")
    # Keep all 240 inputs arbitrary in the route-safety proof. For the
    # off comparison, hardwire its five hypotheses before optimization.
    # This lets identical parts of the two circuits simplify together.
    inactive = binary(["0" if q in controls else "1" for q in extra])
    masked = inputs.copy()
    masked[masked.index(f"input [{len(extra)-1}:0] extra")] = f"input [{len(extra)-1}:0] free_state"
    comparison = [top[0], ",\n".join(masked) + ");",
                  f"wire [{len(extra)-1}:0] extra = free_state & {inactive};", *top[2:]]
    (work / "off.v").write_text("\n".join(comparison) + "\n")
    (work / "cores.json").write_text(json.dumps({"modules": {"reference": a, "variant": b}}))
    return binary(old_reset)


def prove(work):
    old, new = spec("e1")["src"], "e57f70a0cd533becad3c9eda1d380e5ad992ac46"
    for name, tree in [("parent", substitute(work, old, new)), ("trial", new)]:
        print(name, tree, flush=True)
        extract(work, name, tree)
    build(work)
    check_comparison(work)


def check_comparison(work, *, off=None):
    for fill in ("zero", "one"):
        def check(file, tests):
            run(off if file == "off" and off is not None else work, f"""
                read_json cores.json
                read_verilog {file}.v
                hierarchy -check -top check
                proc
                flatten
                check -assert
                setundef -{fill}
                opt -full
                {tests}
            """)

        check("check", """
            sat -prove legal 0 -falsify
            sat -set enable_from_reset 1 -prove invariant 1 -falsify
            sat -prove reenter 0 -falsify
            sat -set guarded 1 -prove safe_next 1 -verify
            sat -set legal 1 -prove invariant 1 -verify
        """)
        print(fill, "enable and return witnesses, route safety and off induction passed", flush=True)
        check("off", """
            sat -set rst_n 1 -prove off 1 -prove same 1 -verify
        """)
        print(fill, "all shared transitions and outputs matched when off", flush=True)


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Run with assertions enabled")
    with tempfile.TemporaryDirectory() as temp:
        prove(Path(temp))
