# SPDX-License-Identifier: Apache-2.0
"""Use the window proof runner on the current ten-site review."""
import os
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import mutate
from window.prove import compare, prove


def planted(file, place):
    fault, = [m for m in mutate.all_candidates([file]) if m[4].split()[0] == file + ":" + place]
    with tempfile.TemporaryDirectory() as tmp:
        return fault[4], (mutate.planted(fault, tmp) / file).read_text()


def spi(place, flag=""):
    name, variant = planted("mimic_spi.v", place)
    prove(name, {"gold.v": (mutate.SRC / "mimic_spi.v").read_text(),
                 "variant.v": variant.replace("module mimic_spi", "module variant"),
                 "spi.sv": (HERE / "spi.sv").read_text()},
          f"read_verilog gold.v variant.v\nread_verilog -formal -sv {flag} spi.sv")


def insert(rtl, file):
    assert rtl.count("endmodule") == 1
    return rtl.replace("endmodule", (HERE / file).read_text() + "\nendmodule")


def startup():
    top = mutate.SHELL[-1]
    files = mutate.CORE + ["mimic_spi.v"]
    bench = {file: (mutate.SRC / file).read_text() for file in files}
    bench[top] = insert((mutate.SRC / top).read_text(), "startup.vh")
    # The receiver samples on both edges. Allow arbitrary receiver
    # outputs instead of constraining them to any clock relationship.
    files.remove("mimic_mrx.v")
    prove("SPI reset premises", bench,
          "read_verilog -lib mimic_mrx.v\nread_verilog " + " ".join(files) +
          f"\nread_verilog -formal {top}\nhierarchy -top {Path(top).stem}\ncutpoint -blackbox",
          Path(top).stem)


def bist(pdk):
    model = (pdk / "RM_IHPSG13_1P_core_behavioral_bm_bist.v").read_text()
    wrapper = (pdk / "RM_IHPSG13_1P_1024x16_c2_bm_bist.v").read_text()
    for place in ("208:21", "209:61"):
        name, variant = planted("mimic_store.v", place)
        prove(name, {"store.v": variant, "wrapper.v": wrapper, "model.v": insert(model, "bist.vh")},
              "read_verilog -DMIMIC_SRAM_MACRO store.v\n"
              "read_verilog -DFUNCTIONAL wrapper.v\nread_verilog -formal model.v", "mimic_store")


if __name__ == "__main__":
    rtl = (mutate.SRC / "mimic_sm.v").read_text()
    prove("mimic_sm.v:602:35 and 615:37", {"sm.v": "`undef FORMAL\n" + insert(rtl, "sm.vh")},
          "read_verilog -formal sm.v", "mimic_sm")
    startup()
    spi("142:22", "-DQUIET")
    spi("142:59")
    spi("145:76", "-DLOAD")
    compare("store", "190:46 339:22")
    if "PDK_SRAM" in os.environ:
        bist(Path(os.environ["PDK_SRAM"]))
    else:
        print("SKIP BIST mux proofs (set PDK_SRAM to the SRAM Verilog directory)")
