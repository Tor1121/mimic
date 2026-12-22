# SPDX-License-Identifier: Apache-2.0
"""Check every old state transition, memory command and output with PIO_COMPAT off.

First materialise both exact source trees with stage.py. Use the FF form of
configuration memory as in the parent proof. The latch timing contract and
both storage implementations in lockstep are separate checks.
"""
import argparse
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


def separate_instructions(mod):
    """Compare the selectors directly, then all their consumers for every word."""
    targets = [b for sm in range(4) for b in
               mod["netnames"][f"g_sm[{sm}].u_sm.instr"]["bits"]]
    assert len(targets) == len(set(targets)) == 64 and all(isinstance(q, int) for q in targets)
    first = max(q for net in mod["netnames"].values() for q in net["bits"] if isinstance(q, int)) + 1
    mapped = {b: first + i for i, b in enumerate(targets)}
    seen = set()
    for c in mod["cells"].values():
        for pin, conn in c["connections"].items():
            if c["port_directions"][pin] != "output":
                continue
            for i, b in enumerate(conn):
                if b in mapped:
                    assert b not in seen
                    seen.add(b)
                    conn[i] = mapped[b]
    assert seen == set(targets)
    port(mod, "words", "input", targets)
    port(mod, "selected", "output", list(mapped.values()))


def build(work, separate=False):
    gold, trial = [cut(work / (k + ".json")) for k in ("parent", "trial")]
    a, b = gold[0], trial[0]
    pairs = match(gold, trial)
    assert split(a, gold[1], list(pairs)) == split(b, trial[1], list(pairs.values()))
    if separate:
        separate_instructions(a)
        separate_instructions(b)
    assert a["ports"].keys() == b["ports"].keys()
    extra = sorted(trial[1].keys() - set(pairs.values()))
    controls = set()
    enables = []
    from_c2 = "pio_compat" in a["netnames"]
    activate_data = "h_wdata == 1"
    if "pio_compat" in b["netnames"]:
        modes = b["netnames"]["output_modes"]["bits"]
        options = b["netnames"]["pio_compat"]["bits"]
        assert len(options) in (4, 5, 6, 8) and len(modes) == 28
        if from_c2:
            assert len(a["netnames"]["pio_compat"]["bits"]) == 5 and len(options) == 8
            shared = options[:5] + modes + b["netnames"]["u_store.fair_pages"]["bits"]
            assert set(shared) <= set(pairs.values()) and len(extra) == 19
            controls.update(options[5:])
            enables.append("(h_addr == 7'h6a && |h_wdata[7:6])")
            activate_data = "(h_wdata == 64 || h_wdata == 128)"
        else:
            controls.update(options + modes)
            if len(options) == 8:
                enables.append("(h_addr == 7'h6a && |(h_wdata[7:0] & 8'hdf))")
            else:
                enables.append(f"(h_addr == 7'h6a && |h_wdata[{len(options)-1}:0])")
    if "u_store.fair_pages" in b["netnames"] and not from_c2:
        controls.update(b["netnames"]["u_store.fair_pages"]["bits"])
        enables.append("(h_addr == 7'h6b && h_wdata[0])")
    assert controls and controls <= set(extra)
    activating = " || ".join(enables)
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
           f"assign legal = rst_n && !(h_we && ({activating}));",
           "assign same = " + " &&\n".join(check) + ";",
           "assign invariant = ctrl_next == 0;",
           f"assign enable_from_reset = rst_n && h_we && !h_re && ({activating}) &&",
           f"    {activate_data} && past == {binary(old_reset)} && extra == 0;", "endmodule"]
    (work / "check.v").write_text("\n".join(top) + "\n")
    (work / "cores.json").write_text(json.dumps({"modules": {"reference": a, "variant": b}}))


def prove(work, variant="b1", separate=False):
    for name, key in [("parent", "parent_src"), ("trial", "src")]:
        print(name, spec(variant)[key], flush=True)
        extract(work, name, spec(variant)[key])
    build(work, separate)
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
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--variant", choices=["b1", *spec()["variants"]], default="b1")
    args.add_argument("--separate", action="store_true",
                      help="Compare word selectors and decoders independently")
    options = args.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        prove(Path(temp), options.variant, options.separate)
