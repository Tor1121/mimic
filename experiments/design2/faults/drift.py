"""Try the unchanged 1,518-byte pin test on individual midpoint corrections."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile

import campaign
import inventory

MODULE = "test_ethernet_store_chip"
NAME = "full_size_ethernet_frame_into_the_store"
TASK = f"{MODULE}.{NAME}.flop"


def check(root, mutate, out, i, edit):
    with tempfile.TemporaryDirectory() as tmp:
        src = mutate.planted(edit, tmp)
        build = src.parent / "sim"
        xml = src.parent / "results.xml"
        log = out / f"{i:03d}.log"
        log.write_text(edit[4] + "\n")
        if campaign.build(src, mutate, log):
            raise RuntimeError("Could not build edit")
        make = ["make", "-s", "WAVES=0", f"SRC_DIR={src}", f"SIM_BUILD={build}",
                f"COCOTB_TEST_MODULES={MODULE}", f"COCOTB_RESULTS_FILE={xml}"]
        code, output = campaign.invoke(make, root / "test", log, TASK)
        image = (build / "sim.vvp").read_bytes()
        if os.fsencode(src / "mimic_mrx.v") not in image:
            raise RuntimeError("Compiled the wrong receiver")
        fail = campaign.simulation_result(code, xml.read_text(), NAME)
        row = dict(index=i, edit=edit[4], passed=[],
                   mutant_sha256=hashlib.sha256((src / edit[0]).read_bytes()).hexdigest())
        if fail:
            if not i or "assert await chip.bridge(eth.poll_raw)()" not in output:
                raise RuntimeError("Expected a failing packet comparison on a planted chip")
            return dict(row, verdict="caught", check=TASK, detail=fail)
        return dict(row, verdict="review" if i else "clean", passed=[TASK])


def run(out, ids):
    out.mkdir(parents=True, exist_ok=True)
    os.environ["PYTHONPATH"] = "../sw/tests"
    with inventory.candidate() as (root, mutate):
        edits = [mutate.NONE, *inventory.changed(mutate)]
        for i in (0, *ids):
            print(i, edits[i][4], flush=True)
            result = check(root, mutate, out, i, edits[i])
            print(i, result["verdict"], result.get("detail", ""), flush=True)
            (out / f"{i:03d}.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("ids", type=int, nargs="+")
    args = parser.parse_args()
    run(args.output.resolve(), args.ids)
