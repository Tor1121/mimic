# SPDX-License-Identifier: Apache-2.0
"""Bound a qualified packet's response with both staged state-machine ROMs."""
import json
from pathlib import Path
import re
import subprocess
import sys

from guarded import verify_change
from later import digest, need
from mimic import regs
from mimic.asm import assemble
from mimic.drivers import e2_command
from mimic.sim import Sim

HERE = Path(__file__).resolve().parent
HARNESS = HERE / "reply_timing.sv"


def firmware(chip, delay):
    source = chip / "sw/examples/e2_command.pio"
    image = assemble(source.read_text())
    sim = Sim()
    e2_command.arm(sim.host, image)
    need(sim.bus.read(regs.CRC_ROUTE) == 4, "Wrong route")
    lines = [f"localparam GUARD = {delay};"]
    for i, prefix, key in [(2, "RX", "receive"), (3, "TX", "forward")]:
        code = image[key].instructions
        value = sum(ins << (j*16) for j, ins in enumerate(code))
        lines.append(f"localparam [511:0] {prefix}_ROM = 512'h{value:0128x};")
        for field in ("CLKDIV", "EXECCTRL", "SHIFTCTRL", "PINCTRL", "EXTCTRL"):
            addr = regs.sm_reg(i, getattr(regs, "SM_"+field))
            bits = sim.bus.read(addr)
            lines.append(f"localparam [31:0] {prefix}_{field} = 32'h{bits:08x};")
    return "\n".join(lines)+"\n"


def run(work, output):
    output.mkdir()
    meta = verify_change(work)
    need(Path(regs.__file__).resolve().is_relative_to(work/"reply"), "Use the staged driver")
    model = work/"reply/src/mimic_sm.v"
    meta.update(machine=digest(model), harness=digest(HARNESS), depth=42)
    for name, delay in (("reply", 2), ("portable", 0)):
        folder = output / name
        folder.mkdir()
        include = folder / "firmware.vh"
        include.write_text(firmware(work/name, delay))
        (folder/"timing.sv").write_bytes(HARNESS.read_bytes())
        (folder/"mimic_sm.v").write_bytes(model.read_bytes())
        cmd = ("read_verilog -formal -sv mimic_sm.v timing.sv; prep -top reply_timing -flatten; "
               "async2sync; chformal -lower; opt_clean; dffunmap; write_smt2 -wires timing.smt2")
        with (folder/"build.log").open("xb") as f:
            subprocess.run(["yosys", "-p", cmd], stdout=f, stderr=subprocess.STDOUT, cwd=folder, check=True)

        def test(filename, *options):
            args = ["yosys-smtbmc", "-s", "bitwuzla", "--presat", "--noprogress", "-t", "42",
                    *options, "timing.smt2"]
            with (folder/filename).open("xb") as f:
                rc = subprocess.run(args, stdout=f, stderr=subprocess.STDOUT, cwd=folder).returncode
            return rc, (folder/filename).read_text()

        rc, log = test("bmc.log", "--dump-vcd", "failure.vcd")
        record = dict(firmware=digest(include), delay=delay)
        if delay:
            need(rc == 0 and "Status: PASSED" in log, "Guard proof failed")
            rc, covers = test("cover.log", "-c")
            hits = [s for s in covers.splitlines() if "Reached cover statement" in s]
            need(rc == 0 and "Status: PASSED" in covers and len(hits) == 18, "Missing cover")
            record.update(bmc="passed", covered=len(hits))
        else:
            line, = [i for i, s in enumerate(HARNESS.read_text().splitlines(), 1) if "assert(t>=width" in s]
            errors = [s for s in log.splitlines() if "Assert failed" in s]
            need(rc == 1 and "Status: FAILED" in log and len(errors) == 1 and
                 f"timing.sv:{line}." in errors[0], "Expected only the old lower-bound failure")
            witness = dict(re.findall(r"Value for anyconst reply_timing\.(\w+).*?:\s+(\d+)$", log, re.M))
            need(set(witness) >= {"width", "enter", "valid"}, "Incomplete counterexample")
            width, start, valid = (int(witness[k]) for k in ("width", "enter", "valid"))
            gap = max(start+8, width+3)+4-width
            need(valid and gap == 7, "Wrong counterexample")
            record.update(bmc="early reply", first_idle_sample=width, pc15=start, first_k_after_idle=gap)
        meta[name] = record
    return meta


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()), indent=2))
