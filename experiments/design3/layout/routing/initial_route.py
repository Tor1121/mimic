# SPDX-License-Identifier: Apache-2.0
"""Check an initial-solver placement before and after its ordinary-spacing route."""
import argparse
import json
from pathlib import Path
import re
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import dev4
import grt_profile
import grt_read
from restore import load,digest,require
from routing import partition,router_place,strips


def hint(work,trial,kind):
    """Check the changed placement against the same pre-placement inputs."""
    chip=work/"chip"
    runs=chip/"runs"
    ref=grt_read.local(work,["ndr-none"])
    saved=load(HERE/f"e1-49-{kind}.json")
    for key in ("version","src","requested","pdk"):
        require(ref[key]==saved[key],"Different "+key)
    first=grt_read.step(runs/"base","globalplacement")
    state=first/"state_in.json"
    cfg=load(first/"config.json")
    if kind=="signal-m1":
        solver=grt_read.step(trial,"globalplacement")
        expected=cfg|grt_profile.FLOOR
        require(load(trial/"resolved.json")==load(runs/"ndr-none/resolved.json")|grt_profile.FLOOR
                and load(chip/"src/config_place-signal-m1.json")==
                load(chip/"src/config_ndr-none.json")|grt_profile.FLOOR,"Unexpected layer configuration")
        log=solver/"openroad-globalplacement.log"
    elif kind in ("groups8","strips8"):
        solver=trial/"01-mimic-routerplacement"
        expected=cfg|dict(meta=dict(step="Mimic.RouterPlacement",librelane_version=dev4.VERSION))
        before=Path(load(state)["def"])
        lef,=cfg["CELL_LEFS"]
        if kind=="strips8":
            info,seeds=strips.reconstruct(HERE,before,Path(lef))
            require(info==load(HERE/"e1-49-strips.json")==load(trial/"seed.json")==saved["partition"],
                    "Different strip assignment")
        else:
            cells,edges=partition.graph(before,Path(lef))
            solution=trial/"input.hgr.part.8"
            info,seeds=partition.start(cells,edges,solution.read_text(),rebalance=True)
            require(digest(solution)==saved["partition"]["answer"],"Different partition")
        require((trial/"seed.txt").read_text()==seeds
                and digest(trial/"seed.txt")==saved["partition"]["seed"]
                and all(saved["partition"][k]==v for k,v in info.items()),"Different initial positions")
        require(digest(HERE/"seed.tcl")==digest(trial/"measure/seed.tcl"),"Different placement hints")
        prepared=(trial/"router-placement.tcl").read_bytes()
        raw=prepared.replace(router_place.SEED+router_place.LINE+router_place.SKIP,router_place.LINE)
        require(router_place.script(raw,seed=True)==prepared,"Different placement script")
        log=solver/"mimic-routerplacement.log"
    else:
        raise ValueError("Unknown starting placement")
    require(load(solver/"config.json")==expected and digest(log)==saved["log_sha256"],
            "Unexpected placement configuration or log")
    grt_read.handover(state,solver/"state_in.json")
    require(grt_read.state(state)==saved["previous"],"Different input files")
    result=solver/"state_out.json"
    require(load(result)["metrics"][dev4.GRID]==0,"Supply grid error")
    require(digest(Path(load(result)["odb"]))==saved["placement"]["odb_sha256"],"Different placement")
    return result,trial/"ordinary"


def start(work,trial,pins):
    if pins in ("signal-m1","groups8","strips8"):
        return hint(work,trial,pins)
    chip=work/"chip"
    runs=chip/"runs"
    reference=load(HERE/f"e1-49-init{pins}.json")
    banks=load(HERE/"e1-49-initial-banks.json")
    base=grt_read.local(work,["ndr-none"])
    for key in ("version","src","requested","pdk"):
        require(base[key]==reference[key],"Different "+key)
    solver=trial/"01-mimic-routerplacement"
    route=trial/"ordinary"
    first=grt_read.step(runs/"base","globalplacement")
    before=first/"state_in.json"
    grt_read.handover(before,solver/"state_in.json")
    require(grt_read.state(before)==reference["previous"],"Different placement inputs")
    router_place.same_inputs(load(first/"config.json"),load(solver/"config.json"))
    require(load(solver/"config.json")["meta"]==dict(step="Mimic.RouterPlacement",
            librelane_version=dev4.VERSION),"Wrong placement step")
    cmd=grt_read.match(r"^(\+ global_placement .+)$",(first/"openroad-globalplacement.log").read_text(),
                       "Original placement")
    log=solver/"mimic-routerplacement.log"
    require(digest(log)==reference["log_sha256"] and
            re.findall(r"^\+ global_placement .+$",log.read_text(),re.M)==
            [cmd+router_place.extra(pins).decode()],"Unexpected placement change")
    prepared=(trial/"router-placement.tcl").read_bytes()
    require(router_place.script(prepared.replace(router_place.extra(pins),b""),pins)==prepared,
            "Different placement script")
    state=solver/"state_out.json"
    for key,expected in banks[str(pins)]["after"].items():
        require(digest(Path(load(state)[key]))==expected,"Different placement "+key)
    require(load(state)["metrics"][dev4.GRID]==0,"Power grid violation")
    return state,route


def finish(work,trial,pins):
    before,run=start(work,trial,pins)
    ordinary=work/"chip/runs/ndr-none"
    cfg=load(run/"resolved.json")
    profile="signal-m1" if pins=="signal-m1" else "ndr-none"
    patch=grt_profile.OPTIONS[profile]
    require(load(ordinary/"resolved.json")|patch==cfg,"Different settings after placement")
    dev4.validate(cfg,resolved=True,classify=True)
    order=("odb-writeverilogheader","checker-powergridviolations","openroad-stamidpnr",
           "openroad-repairdesignpostgpl","odb-manualglobalplacement","openroad-detailedplacement",
           "openroad-cts","openroad-stamidpnr","openroad-resizertimingpostcts",
           "openroad-stamidpnr","openroad-globalrouting")
    for n,name in enumerate(order,1):
        step,=run.glob(f"{n:02}-*")
        require(re.fullmatch(name+r"(?:-\d+)?" if name=="openroad-stamidpnr" else name,step.name[3:]),
                "Unexpected continuation step "+step.name)
        grt_read.handover(before,step/"state_in.json")
        before=step/"state_out.json"
        require(load(before)["metrics"][dev4.GRID]==0,"Power grid error")
    grt_read.clock_rule(grt_read.step(run,"cts"),"none")
    data=grt_read.read_step(step,profile)
    selection={"initial_pins":pins} if type(pins) is int else {"placement":pins}
    return dict(scope="First global route, different initial placement. No extracted timing.",
                **selection,input_sha256=grt_read.state(step/"state_in.json"),
                output_sha256=grt_read.state(before),global_route=data)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work",type=Path)
    parser.add_argument("trial",type=Path)
    parser.add_argument("pins",choices=("150","257","signal-m1","groups8","strips8"))
    parser.add_argument("--after",action="store_true")
    a=parser.parse_args()
    if a.pins.isdecimal():
        a.pins=int(a.pins)
    if a.after:
        print(json.dumps(finish(a.work,a.trial,a.pins),indent=2,allow_nan=False))
    else:
        print(start(a.work,a.trial,a.pins)[0])
