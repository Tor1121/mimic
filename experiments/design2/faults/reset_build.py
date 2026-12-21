"""Can the reset edit be built with the actual latch and memory choices?"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

import campaign
import inventory


def run(out):
    out.mkdir(parents=True, exist_ok=True)
    with inventory.candidate() as (root, mutate):
        candidates = [mutate.NONE, *inventory.changed(mutate)]
        top = Path(mutate.SHELL[-1]).stem
        for i in (0, 41):
            edit = candidates[i]
            with tempfile.TemporaryDirectory() as tmp:
                src = mutate.planted(edit, tmp)
                cfg = json.loads((src / "config.json").read_bytes())
                defines = cfg["VERILOG_DEFINES"]
                if set(defines) != {"MIMIC_IHP_CELLS", "MIMIC_SRAM_MACRO"}:
                    raise ValueError("Different implementation choices")
                memory, = cfg["MACROS"]
                nominal, = cfg["MACROS"][memory]["lib"]["nom_typ_1p20V_25C"]
                model = Path(os.environ["PDK_SRAM"]).parent / "lib" / Path(nominal).name
                if not model.is_file():
                    raise ValueError(model)
                script = "\n".join([
                    f"read_liberty -lib {os.environ['PDK_LIB']}",
                    f"read_liberty -lib {model}",
                    "read_verilog -defer -sv -I. " + " ".join("-D" + flag for flag in defines)
                    + " " + " ".join(mutate.CORE + mutate.SHELL),
                    f"hierarchy -check -top {top}",
                    "proc",
                    "check -assert",
                ])
                (src / "build.ys").write_text(script + "\n")
                log = out / f"reset-{i:03d}.log"
                log.write_text(edit[4] + "\n")
                status, trace = campaign.invoke(["yosys", "-Q", "-s", "build.ys"], src, log, "build")
                error = re.findall(r"ERROR: (Async reset [^\n]+)", trace)
                if not i:
                    if status or error or "Found and reported 0 problems" not in trace:
                        raise RuntimeError(trace[-400:])
                elif status != 1 or len(error) != 1 or "mrx_clock" not in error[0]:
                    raise RuntimeError("Missing synthesis diagnostic. " + trace[-400:])
                result = dict(index=i, edit=edit[4], diagnostic=error,
                              mutant_sha256=hashlib.sha256((src / edit[0]).read_bytes()).hexdigest())
                log.with_suffix(".json").write_text(json.dumps(result, indent=2) + "\n")
                print(i, status, error, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    run(parser.parse_args().output.resolve())
