# SPDX-License-Identifier: Apache-2.0
"""Additional proofs using the window comparators and the functional macro."""
import os
from pathlib import Path
import tempfile

from prove import HERE, compare, insert, mutate, planted, prove


def imem():
    # Only the forced-true edit survives. Select by replacement as well
    # as location, since the sequencer also has a forced-false candidate.
    file = "mimic_seq.v"
    fault, = [m for m in mutate.all_candidates([file])
              if m[4] == file + ":63:17 if (req_imem) -> if (1'b1)"]
    with tempfile.TemporaryDirectory() as tmp:
        variant = (mutate.planted(fault, tmp) / file).read_text()
    prove(fault[4], {"gold.v": (mutate.SRC / file).read_text(),
                     "variant.v": variant.replace("module mimic_seq", "module variant"),
                     "cfg.v": (mutate.SRC / "mimic_cfg.v").read_text(),
                     "config.sv": (HERE.parent / "window/config.sv").read_text()},
          "read_verilog gold.v variant.v cfg.v\nread_verilog -formal -sv config.sv")


def macro(pdk):
    model, wrapper = [(pdk / file).read_text() for file in mutate.SRAM_FILES]
    for site in ("208:58", "208:77", "208:96", "209:22", "209:42"):
        name, variant = planted("mimic_store.v", site)
        prove(name, {"store.v": variant, "wrapper.v": wrapper, "model.v": insert(model, "bist.vh")},
              "read_verilog -DMIMIC_SRAM_MACRO store.v\n"
              "read_verilog -DFUNCTIONAL wrapper.v\nread_verilog -formal model.v", "mimic_store")


if __name__ == "__main__":
    imem()
    compare("seq", "52:25 56:31")
    compare("spi", "143:38 145:39")
    macro(Path(os.environ["PDK_SRAM"]))
