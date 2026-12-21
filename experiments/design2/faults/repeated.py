"""Does the relocated global setup edit still leave every destination alone?"""
import argparse
from pathlib import Path
import subprocess
import tempfile

import inventory


def circuit(mutate, copy, latch):
    files = " ".join(copy + "/" + f for f in mutate.CORE)
    # Retain the actual four-machine address decode, sequencer and consumers.
    # An arbitrary stream of requests over-approximates both host and store.
    return f"""
read_verilog -defer {files}
hierarchy -check -top mimic_core -chparam N_SM 4 -chparam LATCH {latch}
proc
delete mimic_core/t:*mimic_* mimic_core/c:u_seq %d mimic_core/c:u_crc %d mimic_core/t:*mimic_cfg* mimic_core/c:u_* %i %d
delete -output mimic_core/o:*
flatten
hierarchy -top mimic_core
select -assert-count 3 mimic_core/w:u_seq.req mimic_core/w:u_seq.req_addr mimic_core/w:u_seq.req_data
expose -input mimic_core/w:u_seq.req mimic_core/w:u_seq.req_addr mimic_core/w:u_seq.req_data
select -assert-count 16 mimic_core/w:*.q
select -assert-count 2 mimic_core/w:u_pin_match*.q
expose mimic_core/w:*.q mimic_core/w:sw_addr mimic_core/w:sw_data mimic_core/w:sw_setup mimic_core/w:sw_go
opt_clean -purge
select -assert-count 20 mimic_core/o:*
check -assert
async2sync
opt -full
rename mimic_core {copy}
design -stash {copy}
"""


def prove(mutate, edit, latch, control, log):
    if control:
        sat = "sat -falsify -seq 5 -set-init-zero -prove trigger 0 -show trigger"
        expected = "model found: FAIL!"
    else:
        sat = "sat -verify -seq 2 -set-init-zero -tempinduct -maxsteps 5 -prove trigger 0"
        expected = "Induction step proven: SUCCESS!"
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for label, fault in (("gold", mutate.NONE), ("gate", edit)):
            mutate.planted(fault, tmp).rename(work / label)
        script = circuit(mutate, "gold", latch) + circuit(mutate, "gate", latch) + f"""
design -copy-from gold gold
design -copy-from gate gate
miter -equiv -flatten gold gate compare
hierarchy -top compare
opt
check -assert
{sat}
"""
        with log.open("w") as out:
            result = subprocess.run(["yosys", "-Q", "-p", script], cwd=work, stdout=out,
                                    stderr=subprocess.STDOUT, text=True)
        if result.returncode != 0 or expected not in log.read_text():
            raise RuntimeError(str(log) + "\n" + log.read_text()[-900:])
        print(edit[4], "latch" if latch else "flop", expected, flush=True)


def run(output):
    output.mkdir(parents=True, exist_ok=True)
    with inventory.candidate() as (root, mutate):
        moved, = [m for m, tag in inventory.old(root, mutate)
                  if tag == "C" and m[4].startswith("mimic_core.v:400:35 ")]
        changes = list(inventory.changed(mutate))
        for latch, col in enumerate((41, 87)):
            # Break B's setup or go decode, whichever drives this storage.
            control, = [m for m in changes if m[4].startswith(f"mimic_core.v:426:{col} ")]
            prove(mutate, control, latch, True, output / f"repeated-{latch}-control.log")
            prove(mutate, moved, latch, False, output / f"repeated-{latch}.log")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    run(parser.parse_args().output.resolve())
