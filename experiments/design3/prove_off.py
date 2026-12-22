# SPDX-License-Identifier: Apache-2.0
"""Check every old state transition, memory command and output with PIO_COMPAT off.

First materialise both exact source trees with stage.py. Use the FF form of
configuration memory as in the parent proof. The latch timing contract and
both storage implementations in lockstep are separate checks.
"""
import json
from pathlib import Path
import sys
import tempfile

from stage import HERE, spec
sys.path.insert(0, str(HERE.parent / "design2"))
from prove_legacy import binary, cut, extract, port, run, split  # noqa: E402


def match(gold, trial):
    _, old, first = gold
    _, new, second = trial
    names = {alias: q for q in new for alias in second[q]}
    pairs = {}
    for q in old:
        candidate, = {names[a] for a in first[q] if a in names}
        assert old[q][1:] == new[candidate][1:] and old[q][1] is not None
        pairs[q] = candidate
    assert len(pairs) == len(set(pairs.values())) == len(old)
    return pairs


def build(work):
    gold, trial = [cut(work / (k + ".json")) for k in ("parent", "trial")]
    a, b = gold[0], trial[0]
    pairs = match(gold, trial)
    assert split(a, gold[1], list(pairs)) == split(b, trial[1], list(pairs.values()))
    assert a["ports"].keys() == b["ports"].keys()
    extra = sorted(trial[1].keys() - set(pairs.values()))
    controls = set(b["netnames"]["pio_compat"]["bits"] + b["netnames"]["output_modes"]["bits"])
    assert len(controls) == 4 + 7 * 4 and controls <= set(extra)
    assert all(trial[1][q][1] == "0" for q in controls)
    old_reset = [gold[1][q][1] for q in pairs]
    print(len(pairs), "shared bits,", len(extra), "added,", len(controls),
          "at reset, other extra bits unrestricted", flush=True)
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
    port(b, "ctrl_next", "output", [trial[1][q][0] for q in sorted(controls)])
    inputs += [f"input [{len(extra)-1}:0] unconstrained", "output legal",
               "output same", "output invariant", "output enable_from_reset"]
    keep = binary(["0" if q in controls else "1" for q in extra])
    wires.append(f"wire [{len(extra)-1}:0] extra = unconstrained & {keep};")
    wires.append(f"wire [{len(controls)-1}:0] ctrl_next;")
    rev.extend([".extra(extra)", ".ctrl_next(ctrl_next)"])
    top = ["module check(", ",\n".join(inputs) + ");", *wires,
           "reference a(" + ", ".join(ref) + ");",
           "variant b(" + ", ".join(rev) + ");",
           "assign legal = rst_n && !(h_we && h_addr == 7'h6a && |h_wdata[3:0]);",
           "assign same = " + " &&\n".join(check) + ";",
           "assign invariant = ctrl_next == 0;",
           "assign enable_from_reset = rst_n && h_we && !h_re && h_addr == 7'h6a &&",
           f"    h_wdata == 1 && past == {binary(old_reset)} && extra == 0;", "endmodule"]
    (work / "check.v").write_text("\n".join(top) + "\n")
    (work / "cores.json").write_text(json.dumps({"modules": {"reference": a, "variant": b}}))


def prove(work):
    for name, key in [("parent", "parent_src"), ("trial", "src")]:
        print(name, spec()[key], flush=True)
        extract(work, name, spec()[key])
    build(work)
    for fill in ("zero", "one"):
        run(work, f"""
            read_json cores.json
            read_verilog check.v
            hierarchy -check -top check
            proc
            flatten
            check -assert
            setundef -{fill}
            opt -full
            sat -prove legal 0 -falsify
            sat -set enable_from_reset 1 -prove invariant 1 -falsify
            sat -set legal 1 -prove invariant 1 -prove same 1 -verify
        """)
        print(fill, "non-vacuity, enable witness and induction passed", flush=True)


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Run with assertions enabled")
    with tempfile.TemporaryDirectory() as temp:
        prove(Path(temp))
