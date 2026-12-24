# SPDX-License-Identifier: Apache-2.0
"""Construct the real dev4 classes and compare settings without starting any step."""
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path.cwd()))
from librelane import __version__
from librelane.flows import Flow
from librelane.plugins import discovered_plugins
from librelane.state import State
from librelane.steps import OpenROAD


def main(kit):
    if __version__!="3.1.0.dev4" or Path(kit).name!="89d42ee6d2fd9b50b86a1aada6fee6673c3e6008":
        raise ValueError("Wrong tool or PDK")
    path = Path("src/config_merged.json").resolve()
    raw = json.loads(path.read_text())
    steps = raw["meta"]["substituting_steps"]
    cls = Flow.factory.get("Classic").Substitute(steps)
    flow = cls([str(path)],pdk_root=kit,pdk="ihp-sg13cmos5l")
    ids = [k.id for k in flow.Steps]
    seq = ("Project.ExtendPowerStripes","Mimic.CheckPowerGrid","Project.RepairRouting",
           "OpenROAD.DetailedRouting","OpenROAD.RCX","OpenROAD.STAPostPNR",
           "OpenROAD.IRDropReport","Magic.SpiceExtraction","Netgen.LVS","Checker.LVS")
    indices = [ids.index(i) for i in seq]
    if sorted(indices)!=indices or indices[3]!=indices[2]+1:
        raise ValueError("Changed build sequence")
    cfg = flow.config
    for key in ("RUN_DRT","RUN_SPEF_EXTRACTION","RUN_MCSTA","RUN_MAGIC_STREAMOUT",
                "RUN_IRDROP_REPORT","ERROR_ON_PDN_VIOLATIONS","RUN_LVS","RUN_MAGIC_DRC",
                "RUN_ANTENNA_REPAIR","ERROR_ON_TR_DRC","ERROR_ON_LVS_ERROR"):
        if cfg[key] is not True:
            raise ValueError("Check disabled "+key)
    state = State()
    plan = flow.Steps[indices[2]](cfg,state)
    probe = plan.measurement(state)
    final = flow.Steps[indices[3]](cfg,state)
    if not all(isinstance(k,OpenROAD.DetailedRouting) for k in (probe,final)):
        raise ValueError("Expected the native router twice")
    fields = ("DRT_OPT_ITERS","DRT_ANTENNA_REPAIR_ITERS","DRT_ANTENNA_REPAIR_MARGIN")
    values = [[int(d.config[k]) for k in fields] for d in (probe,final)]
    if (values!=[[9,6,15],[60,6,15]] or
            dict(probe.config)!=dict(final.config,DRT_OPT_ITERS=9)):
        raise ValueError("Other settings differ")
    print("LIMITS",json.dumps(dict(steps=indices,fields=fields,values=values,
                                   version=__version__,kit=Path(kit).name)))


if __name__=="__main__":
    main(sys.argv[1])
