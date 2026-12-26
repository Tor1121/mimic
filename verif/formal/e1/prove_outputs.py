# SPDX-License-Identifier: Apache-2.0
"""Induction and negative controls on copies of the chip's machine."""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
FAULTS = {
    "select": ("sel - idx", "sel + idx"),
    "history": ("held_valid <= allow_write", "held_valid <= 1'b1"),
    "mapping": ("replay & ~held_dir", "replay & held_dir"),
}


def check(src, kind, inject, work):
    machine = (src / "mimic_sm.v").read_text()
    if inject:
        old, new = FAULTS[kind]
        if machine.count(old) != 1:
            raise ValueError("Recheck fault site")
        machine = machine.replace(old, new)
    if machine.count("endmodule") != 1:
        raise ValueError("Expected just the state machine")
    body = (HERE / "output_props.vh").read_text()
    (work / "mimic_sm.v").write_text(machine.replace("endmodule", body + "\nendmodule"))
    shutil.copyfile(src / "mimic_regs.vh", work / "mimic_regs.vh")
    mode, verdict = ("bmc", "fail") if inject else ("prove", "pass")
    tag = kind + ("_fault" if inject else "")
    (work / (tag + ".sby")).write_text(f"""[options]
mode {mode}
depth 3
expect {verdict}

[engines]
smtbmc yices

[script]
read_verilog -formal -DCHECK_{kind.upper()} -I. mimic_sm.v
chparam -set MRX 1 -set SUPPORT_COMPAT 1 mimic_sm
prep -top mimic_sm
async2sync
opt

[files]
mimic_sm.v
mimic_regs.vh
""")
    subprocess.run(["sby", "-f", tag + ".sby"], check=True, cwd=work)
    got = (work / tag / "status").read_text().split()[0].lower()
    if got != verdict:
        raise RuntimeError(f"{tag} expected {verdict}, got {got}")
    print(tag, "confirmed", got, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("tree", type=Path, help="staged chip checkout")
    p.add_argument("--only", choices=list(FAULTS))
    a = p.parse_args()
    for key in ([a.only] if a.only else FAULTS):
        with tempfile.TemporaryDirectory() as td:
            for fault in (False, True):
                check(a.tree.resolve() / "src", key, fault, Path(td))
