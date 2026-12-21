"""Check the old receive setting at the pins with both kinds of storage."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

import campaign
import inventory


def run_one(root, src, log, mode):
    build = src.parent / mode
    xml = src.parent / f"{mode}.xml"
    args = ["make", "-s", "WAVES=0", f"SRC_DIR={src}", f"SIM_BUILD={build}",
            "COCOTB_TEST_MODULES=skew_pins", f"COCOTB_RESULTS_FILE={xml}"]
    if mode == "latch":
        cells = Path(os.environ["PDK_CELLS"])
        args.append("MACRO_ARGS=-DMIMIC_IHP_CELLS -DFUNCTIONAL " +
                    " ".join(str(cells / f"sg13cmos5l_{part}.v") for part in ("udp", "stdcell")))
    code, output = campaign.invoke(args, root / "test", log, mode)
    image = (build / "sim.vvp").read_bytes()
    if os.fsencode(src / "mimic_mrx.v") not in image:
        raise RuntimeError("Wrong receiver")
    if (b"sg13cmos5l_stdcell.v" in image) != (mode == "latch"):
        raise RuntimeError("Wrong storage")
    fail = campaign.simulation_result(code, xml.read_text(), "half_clock_correction")
    if not fail:
        return None
    expected = r"delay -?\d+ phase [01] clock \d+ output 4 gave [01] expected [01]"
    witness = re.search(expected, fail)
    if not witness or witness[0] not in output:
        raise RuntimeError(fail)
    line, = [n for n, text in enumerate((inventory.HERE / "skew_pins.py").read_text().splitlines(), 1)
             if "assert seen == frame" in text]
    return f"skew_pins.py:{line} {witness[0]}"


def run(out, ids):
    out.mkdir(parents=True, exist_ok=True)
    os.environ["PYTHONPATH"] = str(inventory.HERE)
    with inventory.candidate() as (root, mutate):
        edits = [mutate.NONE, *inventory.changed(mutate)]
        for i in (0, *ids):
            m = edits[i]
            file = out / f"skew-{i:03d}.json"
            log = file.with_suffix(".log")
            log.write_text(m[4] + "\n")
            with tempfile.TemporaryDirectory() as tmp:
                src = mutate.planted(m, tmp)
                results = {s: run_one(root, src, log, s) for s in ("flop", "latch")}
                print(i, results, flush=True)
                if results["flop"] != results["latch"] or (not i and results["flop"]):
                    raise ValueError("Different storage results or failed clean control")
                row = dict(index=i, edit=m[4], bench="skew", results=results,
                           mutant_sha256=hashlib.sha256((src / m[0]).read_bytes()).hexdigest())
                file.write_text(json.dumps(row, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("ids", type=int, nargs="+")
    args = parser.parse_args()
    run(args.output.resolve(), args.ids)
