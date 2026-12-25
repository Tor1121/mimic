# SPDX-License-Identifier: Apache-2.0
"""Compare optimized RTL with the same state and inputs in both copies."""
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mutate

sample = {m[-1].split()[0]: m for m in mutate.sample(240, 25, mutate.CORE + mutate.SHELL)}
for site in ("cfg.v:52:22", "fifo.v:57:42", "fifo.v:99:31", "sm.v:136:53", "sm.v:499:25"):
    fault = sample["mimic_" + site]
    top = Path(fault[0]).stem
    with tempfile.TemporaryDirectory() as tmp:
        src = mutate.planted(fault, tmp)
        script = ""
        for name, folder in [("gold", mutate.SRC), ("gate", src)]:
            script += f"""
                read_verilog -I{folder} {folder / fault[0]}
                hierarchy -top {top}
                proc; memory; async2sync; opt -full; opt_clean -purge
                rename {top} {name}
                design -stash {name}
            """
        script += """
            design -copy-from gold gold
            design -copy-from gate gate
            equiv_make gold gate equiv
            hierarchy -top equiv
            equiv_struct
            equiv_simple
            equiv_status -assert
        """
        print(fault[-1], flush=True)
        subprocess.run(["yosys", "-q", "-p", script], check=True)
        print("PASS")

# Keep the latch cells and SRAM as opaque instances. Flattening removes
# unused setup ports even through the two CRC blocks.
fault = sample["mimic_core.v:404:35"]
print(fault[-1], flush=True)
with tempfile.TemporaryDirectory() as tmp:
    src = mutate.planted(fault, tmp)
    outputs = []
    for name, folder in [("gold", mutate.SRC), ("gate", src)]:
        output = Path(tmp) / (name + ".v")
        script = f"""
            read_verilog -DMIMIC_IHP_CELLS -DMIMIC_SRAM_MACRO {' '.join(mutate.CORE)}
            hierarchy -top mimic_core
            proc; flatten; opt -full; opt_clean -purge
            write_verilog -noattr {output}
        """
        subprocess.run(["yosys", "-q", "-p", script], cwd=folder, check=True)
        outputs.append(output.read_bytes())
    if outputs[0] != outputs[1]:
        sys.exit("Optimized core netlists differ")
    print("PASS identical optimized core netlists")
