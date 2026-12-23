# SPDX-License-Identifier: Apache-2.0
"""Compare router feedback during placement, before committing to a full route."""
from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path

SCRIPT="b293515d3bf5ac4bdd45498f9de9d842926f16eeb078c78ec48bfc683dffb547"
LIB="3.1.0.dev4"
PDK="89d42ee6d2fd9b50b86a1aada6fee6673c3e6008"
LEF="a3eb8384eb52222fddc36d042a2fef81deb6f048fd7b825ad91e3cae00179d0a"
FLAG=b" -routability_use_grt"
LINE=b"log_cmd global_placement {*}$arg_list"
SEED=b"source [file join [file dirname [info script]] measure seed.tcl]\n"
SKIP=b" -skip_initial_place"


def extra(initial_pins=None):
    if initial_pins is None:
        return FLAG
    if type(initial_pins) is not int or initial_pins not in (150,257):
        raise ValueError("Unrecognised initial placement cutoff")
    return f" -initial_place_max_fanout {initial_pins}".encode()


def script(raw,initial_pins=None,seed=False):
    if seed and initial_pins is not None:
        raise ValueError("Choose one initial placement method")
    flag=SKIP if seed else extra(initial_pins)
    insert=SEED if seed else b""
    if sha256(raw).hexdigest()!=SCRIPT or raw.count(LINE)!=1 or LINE+flag in raw:
        raise ValueError("Need the original dev4 global placement script")
    change=raw.replace(LINE,insert+LINE+flag)
    if change.count(LINE+flag)!=1 or change.replace(insert+LINE+flag,LINE)!=raw:
        raise ValueError("Unexpected Tcl change")
    return change


def same_inputs(original,other):
    if {k:v for k,v in original.items() if k!="meta"}!={k:v for k,v in other.items() if k!="meta"}:
        raise ValueError("Different placement options")


def measure(dest,prepare,initial_pins=None,seed=False):
    from importlib.resources import files
    import yaml
    from librelane import __version__
    from librelane.common import Toolbox
    from librelane.steps import OpenROAD
    if __version__!=LIB or yaml.safe_load(files("librelane").joinpath(
            "pdk_hashes.yaml").read_text())["ihp-sg13"]!=PDK:
        raise ValueError("Unexpected LibreLane or PDK")
    original,=Path("runs/base").resolve().glob("*-openroad-globalplacement")
    root=original.parent
    prev,=root.glob("*-odb-applydeftemplate/state_out.json")
    state=original/"state_in.json"
    if prev.read_bytes()!=state.read_bytes():
        raise ValueError("Unexpected state at global placement")
    if json.loads(state.read_bytes())["metrics"]["design__power_grid_violation__count"]!=0:
        raise ValueError("Unverified power grid")
    cfg=original/"config.json"
    base=json.loads(cfg.read_bytes())
    required=dict(PDK="ihp-sg13cmos5l",PL_TARGET_DENSITY_PCT=49,PL_ROUTABILITY_DRIVEN=True,
                  PL_TIMING_DRIVEN=True,GRT_ADJUSTMENT=0.30,OPENROAD_THREADS=5,
                  PL_KEEP_RESIZE_BELOW_OVERFLOW=None,PL_ROUTABILITY_OVERFLOW_THRESHOLD=None,
                  meta=dict(step="OpenROAD.GlobalPlacement",librelane_version=LIB))
    if any(base[k]!=v for k,v in required.items()):
        raise ValueError("Unexpected settings at entry")
    if seed and (base["PL_SKIP_INITIAL_PLACEMENT"] or
                 sha256((dest/"seed.txt").read_bytes()).hexdigest()!=
                 json.loads((dest/"seed.json").read_bytes())["seed"]):
        raise ValueError("Unexpected initial positions")
    macro,=base["MACROS"].values()
    lef,=macro["lef"]
    if sha256(Path(lef).read_bytes()).hexdigest()!=LEF:
        raise ValueError("Unexpected SRAM LEF")
    class RouterPlacement(OpenROAD.GlobalPlacement):
        id="Mimic.RouterPlacement"
        def get_script_path(self):
            actual=script(Path(super().get_script_path()).read_bytes(),initial_pins,seed)
            target=dest/"router-placement.tcl"
            if not target.exists():
                with target.open("xb") as f:
                    f.write(actual)
            if target.read_bytes()!=actual:
                raise ValueError("Unexpected placement script")
            return str(target)

    step=RouterPlacement.load(cfg,str(state),base["PDK_ROOT"])
    same_inputs(base,json.loads(step.config.dumps()))
    print(step.id,sha256(Path(step.get_script_path()).read_bytes()).hexdigest(),flush=True)
    if prepare:
        return
    out=dest/"01-mimic-routerplacement"
    if out.exists():
        raise ValueError("Choose a new measurement folder")
    step.start(toolbox=Toolbox(str(dest/"tmp")),step_dir=str(out))
    actual=json.loads((out/"config.json").read_bytes())
    same_inputs(base,actual)
    if (actual["meta"]!={"step":step.id,"librelane_version":LIB} or
            json.loads((out/"state_in.json").read_bytes())!=json.loads(state.read_bytes())):
        raise ValueError("Changed step identity or inputs")
    print("Same placement inputs and step configuration",flush=True)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    p.add_argument("--prepare",action="store_true")
    initial=p.add_mutually_exclusive_group()
    initial.add_argument("--seed",action="store_true",help="Use the connectivity partition")
    initial.add_argument("--initial-pins",type=int,choices=(150,257),
                   help="Measure the initial solve with this cutoff instead of using GRT in placement")
    a=p.parse_args()
    os.nice(12)
    measure(a.output.resolve(),a.prepare,a.initial_pins,a.seed)
