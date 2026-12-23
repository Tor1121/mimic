# SPDX-License-Identifier: Apache-2.0
"""Can signal guides use gaps on Metal1? One fixed-placement diagnostic only."""
from argparse import ArgumentParser
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import dev4
import grt_read
from grt_profile import FLOOR
from restore import load,require


def changed(resolved,step=False):
    expected=dict(RT_MIN_LAYER="Metal2",RT_MAX_LAYER="Metal4",RT_CLOCK_MIN_LAYER=None,
                  RT_CLOCK_MAX_LAYER=None,GRT_ADJUSTMENT=0.30,GRT_LAYER_ADJUSTMENTS=[0]*5,
                  GRT_OVERFLOW_ITERS=50)
    if not step:
        expected.update(PDN_RAIL_LAYER="Metal1",CTS_APPLY_NDR="none",PL_TARGET_DENSITY_PCT=49,
                        DRT_OPT_ITERS=60)
        dev4.validate(resolved,resolved=True,classify=True)
    require(all(resolved[k]==v for k,v in expected.items()),"Unexpected control routing settings")
    return resolved|FLOOR


def control(work,grouped=None):
    chip=work/"chip"
    ordinary=chip/"runs/ndr-none"
    report=grt_read.local(work,["ndr-none"])
    require(report==load(HERE/"e1-49-ndr-none.json"),"Different ordinary route")
    if grouped is not None:
        # Reuse only the pre-routing state. Recheck the starting positions,
        # placement and clock commands and every intermediate handover.
        from routing.initial_route import finish
        ordinary=grouped/"ordinary"
        require(finish(work,grouped,"groups8")==load(HERE/"e1-49-groups8-route.json"),
                "Different group route")
    step=grt_read.step(ordinary,"globalrouting")
    state=step/"state_in.json"
    require(load(state)["metrics"][dev4.GRID]==0,"Missing supply check")
    cfg=load(chip/"src/config_ndr-none.json")
    require(not set(cfg).intersection(FLOOR),"Already assigned lower layer")
    trial=cfg|FLOOR
    dev4.validate(trial,classify=True)
    expected=changed(load(ordinary/"resolved.json"))
    return state,trial,expected


def record(work,run,grouped=None):
    control_state,trial,expected=control(work,grouped)
    require(load(run/"resolved.json")==expected,"Unexpected resolved change")
    dev4.validate(expected,resolved=True,classify=True)
    require(load(work/"chip/src/config_metal1.json")==trial,"Different floor input")
    require(run.with_suffix(".exit").read_text().strip()=="0","Router error")
    g=grt_read.step(run,"globalrouting")
    require(load(g/"config.json")==changed(load(control_state.parent/"config.json"),True),
            "Unexpected command configuration")
    grt_read.handover(control_state,g/"state_in.json")
    require(load(g/"state_out.json")["metrics"][dev4.GRID]==0,"Grid changed")
    data=grt_read.read_step(g,"signal-m1")
    require(data["layers"]["Metal1"]["resource"]>0,"Metal1 has no resources")
    base="ordinary" if grouped is None else "grouped"
    return dict(scope=f"Signal guides only. Same input as the {base} route. No extracted timing.",
                version=dev4.VERSION,requested=49,overrides=FLOOR,
                input_sha256=grt_read.state(control_state),
                output_sha256=grt_read.state(g/"state_out.json"),global_route=data)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("work",type=Path)
    p.add_argument("--grouped",type=Path,help="Completed groups8 diagnostic from initial_route.py")
    p.add_argument("--after",type=Path)
    args=p.parse_args()
    if args.after:
        print(json.dumps(record(args.work,args.after,args.grouped),indent=2,allow_nan=False))
    else:
        state,cfg,_=control(args.work,args.grouped)
        dest=args.work/"chip/src/config_metal1.json"
        if args.grouped is not None and dest.exists():
            require(load(dest)==cfg,"Different signal floor settings")
        else:
            with dest.open("x") as f:
                print(json.dumps(cfg,indent=2,allow_nan=False),file=f)
        print(state)
