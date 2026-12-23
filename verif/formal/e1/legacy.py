"""Compare main directly with E1 using the frozen experiment's FF and SRAM cuts."""
from pathlib import Path
import argparse
import json
import subprocess
import sys

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("reference", type=Path)
parser.add_argument("work", type=Path)
args = parser.parse_args()
if not __debug__:
    raise SystemExit("Run with assertions enabled")
ref = args.reference.resolve()
assert subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ref, text=True).strip() == "25a1fff418cd6f2331195b4dfbae7309fe1f4255"
subprocess.run(["git", "diff", "--exit-code", "HEAD"], cwd=ref, check=True)
sys.path.insert(0, str(ref / "experiments/design3"))
from prove_off import cut, extract, match, port, separate_instructions, split
from prove_legacy import miter, run

work = args.work.resolve()
work.mkdir()
trees = ("63bf4aca2ea9a696501b229ed4ec8ed08d2f5cdb", "945759f056e7526925df7302ee953326daeafea7")
assert subprocess.check_output(["git", "rev-parse", "HEAD:src"], text=True).strip() == trees[1]
for name, tree in zip(("base", "trial"), trees):
    extract(work, name, tree)

gold, trial = (cut(work / (name + ".json")) for name in ("base", "trial"))
a, b = gold[0], trial[0]
pairs = match(gold, trial)
shape = split(a, gold[1], list(pairs))
assert shape == split(b, trial[1], list(pairs.values())) and sum(shape.values()) == 94
for module in (a, b):
    separate_instructions(module)
extra = sorted(set(trial[1]) - set(pairs.values()))
controls = set()
for wire in ("pin_match_b", "match_b_q", "mrx_clock", "pio_compat", "output_modes", "u_store.fair_pages"):
    controls.update(b["netnames"][wire]["bits"])
controls.discard("0")
assert controls <= set(extra) and all(trial[1][q][1] == "0" for q in controls)
port(b, "extra", "input", extra)
port(b, "after_extra", "output", [trial[1][q][0] for q in extra])
old_reset = [gold[1][q][1] for q in pairs]
index = [list(pairs).index(q) for q in a["netnames"]["sw_addr"]["bits"]]
assert all(old_reset[i] == "0" for i in index)
mask = ["1" if q in controls else "0" for q in extra]
print(len(pairs), "shared,", len(controls), "held at reset,", len(extra)-len(controls), "free", flush=True)
(work / "cores.json").write_text(json.dumps({"modules": {"reference": a, "variant": b}}))
# 'match' selects the 0x67 activation witness. The assertion covers the entire old map.
wrapper = miter("match", a["ports"], b["ports"], old_reset, index, ["0"]*len(extra), mask, [])
(work / "miter.v").write_text(wrapper)
for fill in ("zero", "one"):
    run(work, f"""
        read_json cores.json
        read_verilog miter.v
        hierarchy -check -top check
        proc
        flatten
        check -assert
        setundef -{fill}
        opt -full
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
    print(fill, "activation witness, legal state and induction passed", flush=True)
