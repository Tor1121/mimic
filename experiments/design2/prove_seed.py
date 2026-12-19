"""Prove exact next state and outputs of the new CRC, even when enabled."""
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from unittest.mock import patch

from prepare import BASE, REPO, TRIALS, git, stage
from prove_legacy import cut, port, run


def extract_crc(work, name, tree):
    path = work / name
    path.mkdir()
    for file in ("mimic_crc.v", "mimic_regs.vh", "mimic_cfg.v"):
        (path / file).write_text(git(REPO, "show", f"{tree}:{file}") + "\n")
    run(work, f"""
        read_verilog -I{name} {name}/mimic_crc.v {name}/mimic_cfg.v
        chparam -set LATCH 0 -set N_SM 4 mimic_crc
        hierarchy -check -top mimic_crc
        proc
        flatten
        opt_clean
        dffunmap
        check -assert
        rename mimic_crc mimic_core
        write_json {name}.json
    """)
    return cut(work / (name + ".json"))


def prove(work):
    with patch.dict(os.environ, GIT_INDEX_FILE=str(work / "index")):
        git(REPO, "read-tree", BASE)
        new = stage(REPO, "crcseed")
    original = TRIALS["crc"]["timing"]["pins"]["source"]
    assert git(REPO, "diff", "--name-only", original, new) == "mimic_crc.v"
    # The proof of the surrounding circuit uses this four-machine core
    # with LATCH=0. Both instances have the parameters proved here.
    core = git(REPO, "show", new + ":mimic_core.v")
    assert re.search(r"parameter\s+N_SM\s*=\s*4,", core)
    assert core.count("mimic_crc #") == 2
    assert core.count("mimic_crc #(.N_SM(N_SM), .LATCH(LATCH))") == 2
    a, before, old_names = extract_crc(work, "first", original)
    b, after, new_names = extract_crc(work, "revised", new)

    # Replace every storage output by an unconstrained state bit. Match
    # resets, edges and all the data inputs, including the profile words.
    by_name = {name: q for q in after for name in new_names[q]}
    pairs = {}
    for q in before:
        other, = {by_name[n] for n in old_names[q] if n in by_name}
        assert before[q][1:] == after[other][1:] and before[q][1] is not None
        pairs[q] = other
    assert set(pairs.values()) == set(after) and len(before) == len(after) > 0
    for module, state, bits in [(a, before, list(pairs)), (b, after, list(pairs.values()))]:
        port(module, "past", "input", bits)
        port(module, "future", "output", [state[q][0] for q in bits])
    (work / "both.json").write_text(json.dumps({"modules": {"old": a, "new": b}}))

    for fill in ("zero", "one"):
        run(work, f"""
            read_json both.json
            miter -equiv -flatten old new compare
            hierarchy -check -top compare
            check -assert
            setundef -{fill}
            opt -full
            sat -prove trigger 0 -verify
        """)
        print(f"Matched all {len(before)} state bits and all outputs with {fill} fill")
    return original, new


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Run with Python assertions enabled")
    with tempfile.TemporaryDirectory() as folder:
        prove(Path(folder))
