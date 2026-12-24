# SPDX-License-Identifier: Apache-2.0
"""Check the serial link with a second simulator and a delayed wire."""
from argparse import ArgumentParser
import gzip
import json
import os
from pathlib import Path
import re
import subprocess

from chain import MODES, audit, setup, stimulus
from observe import digest, expect

HERE = Path(__file__).resolve().parent


def compile_pair(chip, directory, netlist):
    top, = re.findall(r'^  top_module: +"?(\w+)', (chip/"info.yaml").read_text(), re.M)
    cmd = ["iverilog", "-g2012", "-s", "train_link", "-DDUT="+top, "-o", "pair"]
    if netlist:
        ref = Path(os.environ["PDK_ROOT"])/"ihp-sg13cmos5l/libs.ref"
        cells = ref/"sg13cmos5l_stdcell/verilog"
        ram = ref/"sg13cmos5l_sram/verilog"
        data = netlist.read_bytes()
        if data[:2] == b"\x1f\x8b":
            data = gzip.decompress(data)
        (directory/"mapped.v").write_bytes(data)
        cmd.extend(["-DFUNCTIONAL", "-DSIM", cells/"sg13cmos5l_udp.v", cells/"sg13cmos5l_stdcell.v",
                    ram/"RM_IHPSG13_1P_core_behavioral_bm_bist.v",
                    ram/"RM_IHPSG13_1P_1024x16_c2_bm_bist.v", "mapped.v"])
        sources = {"mapped.v":digest(data)}
    else:
        src = chip/"src"
        verilog = [*sorted(src.glob("mimic_*.v")),src/(top+".v")]
        cmd.extend(["-I", src, *verilog])
        sources = {p.name:digest(p.read_bytes()) for p in [*verilog,*sorted(src.glob("*.vh"))]}
    subprocess.run([*cmd,HERE/"chain.sv"],cwd=directory,check=True)
    return sources


def run(directory, mode, seed):
    folder = directory/mode
    folder.mkdir()
    drive = stimulus(setup(),mode,seed)
    (folder/"stim.hex").write_bytes(drive)
    subprocess.run(["vvp","../pair"],cwd=folder,check=True)
    trace = (folder/"trace").read_bytes()
    (directory/(mode+".hex")).write_bytes(drive)
    (directory/(mode+".trace")).write_bytes(trace)
    result = audit(drive,trace)
    (directory/(mode+".json")).write_text(json.dumps(result,indent=2)+"\n")
    return result


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("chip", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--netlist", type=Path)
    p.add_argument("--seed", type=int, default=119)
    p.add_argument("--mode", choices=(*MODES,"all"), default="clean")
    args = p.parse_args()
    args.out.mkdir()
    before = compile_pair(args.chip.resolve(), args.out, args.netlist)
    print(json.dumps(before), flush=True)
    for mode in MODES if args.mode=="all" else (args.mode,):
        result = run(args.out,mode,args.seed)
        print(mode,result["clocks"],len(result["serial"]),result["trace_sha256"],flush=True)
