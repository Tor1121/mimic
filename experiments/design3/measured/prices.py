# SPDX-License-Identifier: Apache-2.0
"""One change at a time to E1. Map the complete isolated MRX-capable machine."""
from argparse import ArgumentParser
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
MAPPER = HERE.parent/"immediate"/"map.py"
V = json.loads((HERE.parent/"identity.json").read_bytes())["variants"]
CORNERS = ("slow","typ","fast")
# Pure elaboration experiments. Keep the old encoding and legacy logic
# wherever a new E1 behaviour is switched off. Never change the staged RTL.
OMIT = {
    "fifo": [("(!measured || cfg_extctrl[31])","1'b1")],
    "status": [("forced | (measured & child_blocked)","forced")],
    "mov": [("wire mov_pins = measured", "wire mov_pins = 1'b0")],
    "v0": [("wire v0       = (SUPPORT_COMPAT != 0) && pio_options[3]", "wire v0       = 1'b0")],
    "read": [("measured ? mem_instr : instr", "instr")],
    "force": [("forced <= measured && forced && exec_new", "forced <= 1'b0")],
    "delay": [("if (!(measured && forced))","if (1'b1)"),
              ("if (!measured) begin phase <= 1'b0; delay <= 5'd0; end",
               "if (!measured) phase <= 1'b0;\n                delay <= 5'd0;")],
    "irq": [("wire poll_irq = active & ~forced & measured & phase", "wire poll_irq = 1'b0"),
            ("phase_n = measured & forced & phase", "phase_n = 1'b0"),
            ("if (phase && !measured)", "if (phase)"),
            ("stall = !measured;  phase_n = 1'b1;  wait_stall = !measured;",
             "stall = 1'b1;  phase_n = 1'b1;  wait_stall = 1'b1;"),
            ("if (!measured) begin phase <= 1'b0; delay <= 5'd0; end",
             "phase <= 1'b0;\n                if (!measured) delay <= 5'd0;")],
}
# Hypothesis only. The measured two-instruction loop cannot select one
# missing issue over three. Count the cost of inhibiting one active edge.
CASES = {"without-"+k:v for k,v in OMIT.items()}
CASES["one-restart"] = [("forced | (en & tick)",
                         "(forced | (en & tick)) & ~(restart & (SUPPORT_COMPAT != 0) & pio_options[2])")]


def source(name):
    path = V["e1"]["src"]+":mimic_sm.v"
    s = subprocess.check_output(["git","show",path],cwd=HERE).decode()
    for old,new in CASES[name]:
        if s.count(old) != 1:
            raise ValueError("Changed RTL at " + old)
        s = s.replace(old,new)
    return s.encode()


def generate(work, names):
    spec = importlib.util.spec_from_file_location("sm_map",MAPPER)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    work.mkdir(exist_ok=True)
    shutil.copyfile(MAPPER.with_name("timing.tcl"),work/"timing.tcl")
    for name in names:
        rtl = work/"models"/name
        src = rtl/"src"
        src.mkdir(parents=True)
        (src/"mimic_sm.v").write_bytes(source(name))
        (src/"mimic_regs.vh").write_bytes(subprocess.check_output(
            ["git","show",V["e1"]["src"]+":mimic_regs.vh"],cwd=HERE))
        tool.build(rtl,work/name)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def report(work):
    measured = json.loads((HERE/"maps.json").read_bytes())
    assert measured["timing_tcl_sha256"] == digest(work/"timing.tcl")
    full = measured["maps"]["e1"]
    results = {}
    for name in CASES:
        out = work/name
        base = json.loads((out/"map.json").read_bytes())
        assert base["name"] == name and base["tool"] == full["tool"]
        assert base["sm_sha256"] == sha256(source(name)).hexdigest()
        assert digest(out/"mapped.v")
        assert base["ff"] == full["ff"]-{"without-irq":3,"without-status":1}.get(name,0)
        base["sha256"] = {"netlist":digest(out/"mapped.v")}
        base["setup_ns"],base["hold_ns"] = {},{}
        for corner in CORNERS:
            path = out/(corner+".log")
            text = path.read_text()
            assert text.startswith("Timing "+corner+"_") and not re.search(r"Warning|Error",text)
            assert f' {2*base["ff"]} D pins 128 pin outputs 0 direct inputs' in text.splitlines()[0]
            values = re.findall(r"^\s*(-?[.\d]+)\s+slack \((?:MET|VIOLATED)\)$",text,re.M)
            assert len(values)==10
            for i,k in enumerate(("setup_ns","hold_ns")):
                row = list(map(float,values[5*i:5*i+5]))
                assert row[0]==min(row[1:])
                base[k][corner] = row[0]
            base["sha256"][corner] = digest(path)
        # Positive area means the feature costs area. Positive slack
        # means its inclusion raised the minimum across the corners.
        sign = 1 if name in ("one-restart",) else -1
        base["increment_um2"] = round(sign*(base["logic_um2"]-full["logic_um2"]),4)
        for key in ("setup","hold"):
            delta = min(base[key+"_ns"].values())-min(x["all_"+key] for x in full["slack_ns"].values())
            base["increment_"+key+"_ns"] = round(sign*delta,6)
        results[name]=base
    return dict(full=digest(HERE/"maps.json"), scope=measured["scope"], experiments=results)


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("Run with assertions")
    p=ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    p.add_argument("--only",nargs="+",choices=CASES)
    p.add_argument("--report",action="store_true")
    args=p.parse_args()
    if args.report:
        print(json.dumps(report(args.out.resolve()),indent=2))
    else:
        generate(args.out.resolve(),args.only or list(CASES))
