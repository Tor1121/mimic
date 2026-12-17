# SPDX-License-Identifier: Apache-2.0
"""Run each proof in a private directory, using the mutation tool's edits."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import mutate


def prove(name, bench, script, top="compare"):
    print(name, flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        shutil.copy(mutate.SRC / "mimic_regs.vh", work)
        for file, content in bench.items():
            (work / file).write_text(content)
        (work / "check.sby").write_text(f"""[options]
mode prove
depth 5
[engines]
{"abc pdr" if top == "compare" else "smtbmc bitwuzla"}
[script]
{script}
prep -top {top} -flatten
async2sync
{"techmap; opt; setundef -anyseq" if top == "compare" else ""}
[files]
mimic_regs.vh
""" + "\n".join(bench) + "\n")
        subprocess.run(["sby", "-f", "check.sby"], cwd=work, check=True)


def compare(block, places):
    file = f"mimic_{block}.v"
    gold = (mutate.SRC / file).read_text()
    for place in places.split():
        mutant, = [m for m in mutate.all_candidates([file]) if m[4].split()[0] == file + ":" + place]
        with tempfile.TemporaryDirectory() as tmp:
            variant = (mutate.planted(mutant, tmp) / file).read_text()
        bench = {"gold.v": gold, "variant.v": variant.replace("module mimic_" + block, "module variant")}
        script = "read_verilog gold.v variant.v\n"
        flags = ""
        if block == "spi":
            wrapper = "spi.sv"
            script += "proc\nexpose mimic_spi/w:load_read mimic_spi/w:sck_fall\n"
            flags = {"142:40": "-DSELECT", "145:55": "-DWORD"}.get(place, "")
        elif block == "store":
            # The word the memory gives becomes an input of each copy, and
            # the four lines to the memory become outputs to compare.
            wrapper = "relabel.sv"
            lines = " ".join(f"{m}/w:m_{w}" for m in ("mimic_store", "variant")
                             for w in ("wen", "ren", "addr", "din"))
            script += f"proc\nexpose -input mimic_store/w:m_dout variant/w:m_dout\nexpose {lines}\n"
        else:
            wrapper = "config.sv"
            bench["cfg.v"] = (mutate.SRC / "mimic_cfg.v").read_text()
            script += "read_verilog cfg.v\n"
        bench[wrapper] = (HERE / wrapper).read_text()
        prove(mutant[4], bench, script + f"read_verilog -formal -sv {flags} {wrapper}")


if __name__ == "__main__":
    for block in ("sm", "store"):
        top = "mimic_" + block
        rtl = (mutate.SRC / (top + ".v")).read_text()
        props = (HERE / (block + ".vh")).read_text()
        # Read without FORMAL to exclude the unrelated in-tree assumptions.
        rtl = ("`undef FORMAL\n" + rtl).replace("endmodule", props + "\nendmodule")
        prove(top, {"check.v": rtl}, "read_verilog -formal check.v", top)
    compare("seq", "51:25 53:25 54:25 55:25")
    compare("spi", "142:40 142:75 143:22 143:53 144:23 144:59 144:72 145:55 146:25 146:42 146:59 146:79")
    compare("store", "85:90")
    try:
        compare("store", "263:17")  # a real fault: the same comparison must fail
    except subprocess.CalledProcessError:
        pass
    else:
        raise SystemExit("the store comparison passed with a real fault planted")
