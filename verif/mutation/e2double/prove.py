# SPDX-License-Identifier: Apache-2.0
"""Six planted faults cannot change what the chip does: Yosys compares the
Verilog with and without each one. Every block has the settings it has in the
chip. With a block's default settings some of its functions are left out, and
a fault in them would look harmless.

One fault that is known to matter is compared the same way, and must be found.

Runs with Yosys 0.33 and with the oss-cad-suite of 2026-06-01."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mutate

YOSYS = os.environ.get("MUTATE_YOSYS", "yosys")
# By place and change, among every fault the generator can plant. A sample
# would be another one after any edit of the Verilog.
faults = {m[-1]: m for m in mutate.all_candidates(mutate.CORE + mutate.SHELL)}


def yosys(script, folder):
    return subprocess.run([YOSYS, "-q", "-p", script], cwd=folder, capture_output=True, text=True)


def core(folder, output):
    """The whole chip behind the SPI port, simplified. The latch cells and
    the memory stay closed boxes."""
    run = yosys(f"""
        read_verilog -DMIMIC_IHP_CELLS -DMIMIC_SRAM_MACRO {' '.join(mutate.CORE)}
        hierarchy -top mimic_core
        proc; flatten; opt -full; opt_clean -purge
        write_verilog -noattr {output}
    """, folder)
    if run.returncode:
        sys.exit(run.stdout + run.stderr)
    return Path(output).read_bytes()


def equivalent(top, settings, faulty):
    """Same outputs for every input, from every equal state."""
    script = ""
    for name, folder in (("gold", mutate.SRC), ("gate", faulty)):
        script += f"""
            read_verilog -I{folder} {' '.join(str(Path(folder) / f) for f in mutate.CORE)}
            chparam {' '.join(f'-set {k} {v}' for k, v in settings.items())} {top}
            hierarchy -top {top}
            proc; flatten; memory; async2sync; opt -full; opt_clean -purge
            rename {top} {name}
            design -stash {name}
        """
    run = yosys(script + """
        design -copy-from gold gold
        design -copy-from gate gate
        equiv_make gold gate equiv
        hierarchy -top equiv
        equiv_simple -undef
        equiv_induct -undef -seq 3
        equiv_status -assert
    """, mutate.SRC)
    said = run.stdout + run.stderr
    if run.returncode and "unproven $equiv cells" not in said:
        sys.exit(said)              # it stopped for another reason
    return not run.returncode


# The settings below, as mimic_core.v writes them.
written = (Path(mutate.SRC) / "mimic_core.v").read_text()
for text in ("mimic_sm #(.SM_ID(g), .MRX(g == 0), .SUPPORT_COMPAT(1)) u_sm",
             "mimic_mrx #(.SUPPORT_48(1)) u_mrx"):
    if written.count(text) != 1:
        sys.exit("mimic_core.v has other settings than this comparison: " + text)
MACHINES = [{"SM_ID": g, "MRX": int(g == 0), "SUPPORT_COMPAT": 1} for g in range(4)]
RECEIVER = [{"SUPPORT_48": 1}]


def harmless(top, chosen, where):
    """Stop unless the block does the same with this fault, at every setting."""
    with tempfile.TemporaryDirectory() as planted:
        src = mutate.planted(faults[where], planted)
        for settings in chosen:
            if not equivalent(top, settings, src):
                sys.exit(f"Not proved with {settings}: {where}")
    print(f"PASS equivalent at the chip's {len(chosen)} setting(s) of {top}:", where, flush=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        original = core(mutate.SRC, Path(tmp) / "original.v")
        for site in ("core.v:414:35 & -> |", "cfg.v:52:22 if (LATCH) -> if (1'b1)",
                     "fifo.v:57:42 + -> -", "fifo.v:99:31 4'd0 -> 4'd1"):
            fault = faults["mimic_" + site]
            with tempfile.TemporaryDirectory() as planted:
                if core(mutate.planted(fault, planted), Path(tmp) / "faulty.v") != original:
                    sys.exit("The simplified chips differ: " + fault[-1])
            print("PASS the simplified chip is the same, byte for byte:", fault[-1], flush=True)

    for site in ("sm.v:137:53 3'd5 -> 3'd4", "sm.v:504:25 3'd3 -> 3'd2"):
        harmless("mimic_sm", MACHINES, "mimic_" + site)

    fault = faults["mimic_mrx.v:70:60 6'd23 -> 6'd22"]
    if not equivalent("mimic_mrx", {"SUPPORT_48": 1}, mutate.SRC):
        sys.exit("The receiver is not found equal to itself")
    with tempfile.TemporaryDirectory() as planted:
        if equivalent("mimic_mrx", {"SUPPORT_48": 1}, mutate.planted(fault, planted)):
            sys.exit("The comparison missed a fault that matters")
    print("PASS the comparison finds the fault that matters:", fault[-1])
