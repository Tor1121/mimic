# SPDX-License-Identifier: Apache-2.0
"""Preserve the configuration latches, clock gates and SRAM as actual cell instances."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from stage import REPO, spec
from prove_off import run

LATCH = "sg13cmos5l_dlhrq_1"
GATE = "sg13cmos5l_lgcp_1"
RAM = "RM_IHPSG13_1P_1024x16_c2_bm_bist"
CELLS = f"""module {LATCH}(input D, GATE, RESET_B, output Q); endmodule
module {GATE}(input CLK, GATE, output GCLK); endmodule
"""


def extract(work, name, tree):
    """Load exactly the named tree, never a working copy with local edits."""
    directory = work/name
    directory.mkdir()
    snapshot = subprocess.check_output(["git", "archive", tree], cwd=REPO)
    subprocess.run(["tar", "-x", "-C", directory], input=snapshot, check=True)
    run(work, f"""
        read_verilog -lib cells.v {name}/{RAM}.v
        read_verilog -DMIMIC_SRAM_MACRO -DMIMIC_IHP_CELLS -I{name} {name}/mimic_*.v
        chparam -set LATCH 1 mimic_core
        hierarchy -check -top mimic_core
        proc
        flatten
        memory_map
        opt_clean
        dffunmap
        check -assert
        write_json {name}.raw.json
    """)
    data = (work/f"{name}.raw.json").read_bytes()
    return dict(src=tree, sha256=sha256(data).hexdigest())


def prepare(work, variant):
    model = source_pair(variant)
    work.mkdir()
    (work/"cells.v").write_text(CELLS)
    names = {"parent": "parent_src", "trial": "src"}
    sources = {name: extract(work, name, model[key]) for name, key in names.items()}
    (work/"inputs.json").write_text(json.dumps(sources, indent=2)+"\n")
    return sources


def source_pair(variant):
    model = spec(variant)
    if variant == "e1":
        return dict(model, parent_src=spec("c2")["src"])
    return model


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    p.add_argument("variant", choices=["c2", "d2", "e1"])
    args = p.parse_args()
    print(prepare(args.work.resolve(), args.variant))
