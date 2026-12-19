"""Check the combined chip on the original register map with both new controls idle."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from combine import BASE, REPO, SOURCE, SPEC, git, stage
from prove_legacy import ENABLE, extract, make_proof, run


def check(work):
    with patch.dict(os.environ, GIT_INDEX_FILE=str(work / "index")):
        git(REPO, "read-tree", BASE)
        source = stage(REPO)
    extract(work, "base", SOURCE)
    extract(work, "joint", source)
    # Both trials keep all new state at reset on the old address space.
    # Use the same extracted chip twice, changing only the address of
    # the write that should take it out of that state.
    assert SPEC["features"] == ["match", "rxfast"]
    for case in SPEC["features"]:
        (work / (case + ".json")).hardlink_to(work / "joint.json")
        make_proof(case, work)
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
            print(source, fill, f"negative control at 0x{ENABLE[case]:02x} and induction passed",
                  flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with Python assertions enabled")
    with TemporaryDirectory() as scratch:
        check(Path(scratch))
