# SPDX-License-Identifier: Apache-2.0
"""Compare latch and clock-gate pins in C2, D2 or E1 with new options off."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from fabrication import CELLS, prepare, source_pair
from domains import pair, require
from prove_off import build


def check(work, variant):
    model = source_pair(variant)
    sources = json.loads((work/"inputs.json").read_bytes())
    require(sources["parent"]["src"] == model["parent_src"] and
            sources["trial"]["src"] == model["src"], "Mismatched RTL")
    require((work/"cells.v").read_text() == CELLS, "Cell interface changed")
    observed = pair(work, sources, common=5608 if variant=="e1" else 5418)
    require(observed["extra_registers"] == {"c2":190, "d2":191, "e1":19}[variant], "Extra register count")
    build(work, separate=True)
    harness = (work/"check.v").read_text()
    # E1 keeps both pre-existing policies arbitrary and exercises both new bits.
    writes = [(106,64),(106,128)] if variant=="e1" else [(106,1),(107,1)]
    activate = "\n".join(
        f"sat -set miswire 0 -set latch_state 0 -set enable_from_reset 1 -set h_addr {a} "
        + (f"-set h_wdata {d} " if variant=="e1" else "")
        + "-prove invariant 1 -falsify" for a,d in writes)
    for fill in ("zero", "one"):
        print("checking", fill, flush=True)
        program = f"""
            read_json cores.json
            read_verilog check.v
            hierarchy -check -top check
            proc
            flatten
            check -assert
            setundef -{fill}
            opt -full
            sat -set miswire 0 -prove legal 0 -falsify
            {activate}
            sat -set miswire 0 -set legal 1 -prove invariant 1 -prove same 1 -verify
            sat -set miswire 1 -set legal 1 -prove same 1 -falsify
            sat -set miswire 2 -set legal 1 -prove same 1 -falsify
            sat -set miswire 4 -set legal 1 -prove same 1 -falsify
        """
        log = work/(fill+".log")
        with log.open("wb") as output:
            subprocess.run(["yosys", "-Q", "-p", program], cwd=work, stdout=output,
                           stderr=subprocess.STDOUT, check=True)
        raw = log.read_text()
        require(raw.count("SAT proof finished - model found: FAIL!") == 6 and
                raw.count("SAT proof finished - no model found: SUCCESS!") == 1, "SAT outcomes")
        print(fill, "clean induction, two activation witnesses, three miswires detected", flush=True)
    result = dict(variant=variant, parent=model["parent_src"], src=model["src"],
                  **observed, fills=["zero","one"], controls_per_fill=3,
                  activation_addresses=[a for a,d in writes],
                  harness_sha256=sha256(harness.encode()).hexdigest())
    if variant=="e1":
        result["activation_writes"] = writes
    return result


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Run with assertions enabled")
    p = ArgumentParser(description=__doc__)
    p.add_argument("variant", choices=("c2","d2","e1"))
    p.add_argument("work", type=Path)
    p.add_argument("--prepared", action="store_true",
                   help="Use a completed local fabrication.py extraction")
    a = p.parse_args()
    work = a.work.resolve()
    if not a.prepared:
        prepare(work, a.variant)
    dest = work/"result.json"
    require(not dest.exists(), "Use a fresh results directory")
    result = check(work, a.variant)
    with dest.open("x") as out:
        print(json.dumps(result, indent=2), file=out)
