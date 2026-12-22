# SPDX-License-Identifier: Apache-2.0
"""One arbitrary edge of the full core. Preserve all existing modes in the C2 comparison."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

LAB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB))
from prove_off import binary, cut, extract, match, port, separate_instructions, split
from stage import spec

BASES = {"c2":spec("c2")["src"], "a":spec("c2")["parent_src"]}


def witness(folder, parent, separate):
    g, t = [cut(folder/(name+".json")) for name in (parent,"trial")]
    a, b = g[0], t[0]
    pairs = match(g, t)
    shape = split(a, g[1], list(pairs))
    assert shape == split(b, t[1], list(pairs.values()))
    assert len(pairs) >= 5418 and sum(shape.values()) == 94
    if separate:
        separate_instructions(a)
        separate_instructions(b)
    extra = sorted(set(t[1])-set(pairs.values()))
    mode = b["netnames"]["pio_compat"]["bits"]
    assert len(mode) == 8
    asserted = mode[5:]
    forbidden = "(h_addr == 7'h6a && |h_wdata[7:6])"
    if parent == "a":
        asserted = mode + b["netnames"]["output_modes"]["bits"] + b["netnames"]["u_store.fair_pages"]["bits"]
        forbidden = ("((h_addr == 7'h6a && |(h_wdata[7:0] & 8'hdf)) || "
                     "(h_addr == 7'h6b && h_wdata[0]))")
    assert set(asserted) <= set(extra) | {"0"}
    control = sorted(set(asserted) - {"0"})
    assert all(t[1][q][1] == "0" for q in control)
    assert set(mode[6:]) <= set(control)
    if parent == "c2":
        # Every old mode register, including the arbiter, is unrestricted.
        assert set(mode[:5]+b["netnames"]["output_modes"]["bits"]+
                   b["netnames"]["u_store.fair_pages"]["bits"]) <= set(pairs.values())
        assert len(extra)-len(control) == 16
    print(parent, len(pairs), "common bits,", len(control), "held low,",
          len(extra)-len(control), "unconstrained extras", flush=True)
    assert a["ports"].keys() == b["ports"].keys()
    inputs, wires, orig, new, checks = [], [], [], [], []
    for name, p in a["ports"].items():
        q = b["ports"][name]
        n = len(p["bits"])
        assert len(q["bits"]) == n and q["direction"] == p["direction"]
        if p["direction"] == "input":
            inputs.append(f"input [{n-1}:0] {name}")
            new.append(f".{name}({name})")
            orig.append(new[-1])
        else:
            assert p["direction"] == "output"
            wires.append(f"wire [{n-1}:0] a_{name}, b_{name};")
            orig.append(f".{name}(a_{name})")
            new.append(f".{name}(b_{name})")
            checks.append(f"(a_{name} == b_{name})")
    port(b, "extra", "input", extra)
    port(b, "next_mode", "output", [t[1][q][0] for q in control])
    inputs.extend([f"input [{len(extra)-1}:0] aux", "output legal", "output same",
                   "output invariant", "output at_reset", "output [1:0] enabled"])
    keep = binary(["0" if q in control else "1" for q in extra])
    reset = binary([g[1][q][1] for q in pairs])
    wires.extend([f"wire [{len(extra)-1}:0] extra = aux & {keep};",
                  f"wire [{len(control)-1}:0] next_mode;"])
    new.extend([".extra(extra)", ".next_mode(next_mode)"])
    text = ["module check(", ",\n".join(inputs)+");", *wires,
            "reference a("+", ".join(orig)+");",
            "trial b("+", ".join(new)+");",
            f"assign legal = rst_n && !(h_we && {forbidden});",
            "assign same = "+" &&\n".join(checks)+";",
            "assign invariant = next_mode == 0;",
            f"assign at_reset = rst_n && past == {reset} && extra == 0;",
            f"assign enabled = {{next_mode[{control.index(mode[7])}],"
            f" next_mode[{control.index(mode[6])}]}};",
            "endmodule"]
    (folder/"check.v").write_text("\n".join(text)+"\n")
    (folder/"cores.json").write_text(json.dumps({"modules":{"reference":a,"trial":b}}))
    return dict(reference=BASES[parent], trial=spec("e1")["src"],
                memory_command=sum(shape.values()), common_state=len(pairs),
                controls=len(control), arbitrary_state=len(extra)-len(control),
                separate_selectors=separate)


def prove(work, parent, separate):
    work.mkdir()
    for name,tree in ((parent,BASES[parent]),("trial",spec("e1")["src"])):
        print(name, tree, flush=True)
        extract(work,name,tree)
    summary = witness(work,parent,separate)
    for fill in ("zero","one"):
        program = f"""read_json cores.json
read_verilog check.v
hierarchy -check -top check
proc
flatten
check -assert
setundef -{fill}
opt -full
sat -prove legal 0 -falsify
sat -set at_reset 1 -set h_we 1 -set h_re 0 -set h_addr 106 -set h_wdata 64 -set enabled 1 -prove invariant 1 -falsify
sat -set at_reset 1 -set h_we 1 -set h_re 0 -set h_addr 106 -set h_wdata 128 -set enabled 2 -prove invariant 1 -falsify
sat -set legal 1 -prove invariant 1 -prove same 1 -verify
"""
        (work/(fill+".ys")).write_text(program)
        log = work/(fill+".log")
        with log.open("wb") as out:
            subprocess.run(["yosys","-Q",fill+".ys"],cwd=work,check=True,
                           stdout=out,stderr=subprocess.STDOUT)
        records = [s for s in log.read_text().splitlines() if "SAT proof finished" in s]
        assert len(records) == 4 and all("FAIL" in s for s in records[:3])
        assert "SUCCESS" in records[-1]
        print(fill, "legal input, both activation witnesses and induction passed",flush=True)
        summary[fill] = dict(witnesses=3,induction=True)
    summary["miter_sha256"] = sha256((work/"check.v").read_bytes()).hexdigest()
    (work/"proof.json").write_text(json.dumps(summary,indent=2)+"\n")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("parent",choices=BASES)
    p.add_argument("work",type=Path)
    p.add_argument("--separate",action="store_true",
                   help="Check the selector itself, then the consumers with arbitrary independent words")
    args=p.parse_args()
    prove(args.work.resolve(),args.parent,args.separate)
