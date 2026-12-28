# SPDX-License-Identifier: Apache-2.0
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import mutate

# By place and change, among every fault the generator can plant. A sample
# would be another one after any edit of the Verilog.
faults = {m[-1]: m for m in mutate.all_candidates(mutate.CORE + mutate.SHELL)}
cells = Path(os.environ["PDK_CELLS"])
sram = Path(os.environ["PDK_SRAM"])
for fault in [mutate.NONE, faults["mimic_mrx.v:70:60 6'd23 -> 6'd22"]]:
    with tempfile.TemporaryDirectory() as tmp:
        src = mutate.planted(fault, tmp)
        binary = Path(tmp) / "frame"
        subprocess.run(["iverilog", "-g2012", "-s", "frame", "-o", binary,
                        "-DMIMIC_IHP_CELLS", "-DMIMIC_SRAM_MACRO", "-I", src,
                        cells / "sg13cmos5l_udp.v", cells / "sg13cmos5l_stdcell.v",
                        *(sram / f for f in mutate.SRAM_FILES),
                        *(src / f for f in mutate.CORE + mutate.SHELL), HERE / "frame.v"],
                       check=True)
        run = subprocess.run(["vvp", binary], stdout=subprocess.PIPE, text=True, timeout=30)
        print(fault[-1], run.stdout)
        if fault == mutate.NONE:
            run.check_returncode()
        elif not run.returncode or "false frame: EXECCTRL=0001f000" not in run.stdout:
            sys.exit("Expected a false frame on the mutant")
