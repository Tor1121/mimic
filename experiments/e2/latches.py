# SPDX-License-Identifier: Apache-2.0
"""Verify every enable and distinguish the old inventory from the extra CRC copy."""
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import sys


def census(text):
    cells = re.findall(r"^\s*sg13cmos5l_dlhrq_1\s+(\S+)\s*\(", text, re.M)
    names = [n.replace("\\", "") for n in cells]
    if len(names) != len(set(names)):
        raise ValueError("Duplicate latch")
    aux = {n for n in names if n.startswith("u_core.u_aux_crc.")}
    expected = {f"u_core.u_aux_crc.u_{reg}.g_bit[{i}].genblk1.g_latch.u_latch"
                for reg in ("poly_a", "poly_b", "res_a", "res_b", "seed_a", "seed_b", "ctrl")
                for i in ((0, 1, 2, 8, 9, 10) if reg == "ctrl" else range(32))}
    if aux != expected or len(aux) != 198:
        raise ValueError("Wrong auxiliary bank")
    other = set(names) - aux
    if len(other) != 2963 or not {n.replace("u_aux_crc", "u_crc") for n in aux} <= other:
        raise ValueError("Wrong legacy inventory")
    return frozenset(names)


def synthesis(chip):
    meta = chip.parent / "evidence"
    search = meta / "placement" if (meta / "selection.json").exists() else chip / "runs/wokwi"
    synth, = search.glob("*-yosys-synthesis/*.nl.v")
    return synth


def check(chip, netlist):
    synth = synthesis(chip)
    names = census(netlist.read_text())
    if names != census(synth.read_text()):
        raise ValueError("Post-route inventory differs from synthesis")
    result = subprocess.check_output([sys.executable, "-B", chip / "verif/netlist/check_latches.py",
                                      netlist], text=True)
    if "3161 latches" not in result.splitlines() or result.splitlines()[-1] != "PASS":
        raise ValueError("Structural latch check did not pass")
    print(result, end="")
    print("2963 original + 198 auxiliary")
    print("inventory", sha256("\n".join(sorted(names)).encode()).hexdigest())


if __name__ == "__main__":
    check(*(Path(s).resolve() for s in sys.argv[1:]))
