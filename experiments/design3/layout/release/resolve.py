# SPDX-License-Identifier: Apache-2.0
"""Build real release steps and exercise only the two guide calls on a saved database."""
from pathlib import Path
import json
import sys

sys.path.insert(0,str(Path.cwd()))
from librelane import __version__
from librelane.common import Path as View, Toolbox
from librelane.flows import Flow
from librelane.plugins import discovered_plugins
from librelane.state import State, DesignFormat
from librelane.steps import OpenROAD


def main(kit,odb,work):
    if __version__!="3.1.0" or kit.name!="e73adb4045731ddec21634146d536380057f6a26":
        raise ValueError("Unexpected release or PDK")
    path = Path("src/config_merged.json").resolve()
    raw = json.loads(path.read_text())
    cls = Flow.factory.get("Classic").Substitute(raw["meta"]["substituting_steps"])
    flow = cls([str(path)],pdk_root=str(kit),pdk="ihp-sg13cmos5l")
    names = [s.id for s in flow.Steps]
    order = ["Project.ExtendPowerStripes","Mimic.SRAMCheckPowerGrid","Project.RepairRouting",
             "OpenROAD.DetailedRouting","OpenROAD.RepairAntennasPostDRT","OpenROAD.RCX",
             "OpenROAD.STAPostPNR","Mimic.OpenROAD.IRDropReport","Mimic.Magic.SpiceExtraction",
             "Netgen.LVS","Checker.LVS"]
    positions = [names.index(k) for k in order]
    if positions!=sorted(positions) or positions[3]!=positions[2]+1:
        raise ValueError("Wrong route or check order")
    cfg = flow.config
    for key in ("RUN_DRT","RUN_SPEF_EXTRACTION","RUN_MCSTA","RUN_MAGIC_STREAMOUT",
                "RUN_IRDROP_REPORT","ERROR_ON_PDN_VIOLATIONS","RUN_LVS","RUN_MAGIC_DRC",
                "RUN_ANTENNA_REPAIR","ERROR_ON_TR_DRC","ERROR_ON_LVS_ERROR","ERROR_ON_ILLEGAL_OVERLAPS"):
        if cfg[key] is not True:
            raise ValueError("Missing check "+key)
    expect = dict(CTS_APPLY_NDR="half",CTS_SINK_CLUSTERING_SIZE=None,OPENROAD_THREADS=5,
                  DRT_OPT_ITERS=60,DRT_SEED=-1,DRT_ANTENNA_REPAIR_ITERS=6,DRT_ANTENNA_REPAIR_MARGIN=15,
                  RT_MIN_LAYER="Metal2",RT_MAX_LAYER="Metal4",GRT_OVERFLOW_ITERS=50,
                  PL_TARGET_DENSITY_PCT=49,RUN_POST_GRT_RESIZER_TIMING=False)
    observed = {k:cfg[k] for k in expect}
    if observed!=expect:
        raise ValueError("Unexpected resolved settings "+str(observed))
    state = State({DesignFormat.ODB:View(str(odb))})
    repair = flow.Steps[positions[2]](cfg,state)
    probe = OpenROAD.DetailedRouting(repair.config,state)
    final = flow.Steps[positions[3]](cfg,state)
    if dict(probe.config)!=dict(final.config) or probe.config["DRT_OPT_ITERS"]!=60:
        raise ValueError("Probe and final routing options differ")
    print("RELEASE SETTINGS",json.dumps(dict(version=__version__,kit=kit.name,steps=positions,
          settings=expect)),flush=True)
    repair.step_dir = str(work)
    repair.toolbox = Toolbox(work/"toolbox")
    planned = repair.guided(state,"guides-probe")
    views,updates = repair.finish(planned,{})
    if updates or set(views)!={DesignFormat.ODB} or not Path(views[DesignFormat.ODB]).is_file():
        raise ValueError("Wrong planner result")
    for name,source in (("guides-probe",odb),("guides-final",planned[DesignFormat.ODB])):
        folder = work/name
        audit = json.loads((folder/"guide-audit.json").read_text())
        if audit["status"]!="applied" or audit["counts"]["preserve"]!=110:
            raise ValueError("Missing audit")
        if json.loads((folder/"state_in.json").read_text())["odb"]!=str(source):
            raise ValueError("Unmatched input")
        if name=="guides-probe" and audit["input_odb"]!="ca8773a3fb0799480705f87748bca92741fdbedbd142a02e528c633b1b28ee45":
            raise ValueError("Wrong saved file")
        print("RELEASE GUIDE",name,audit["overlay"],audit["input_odb"],flush=True)


if __name__=="__main__":
    main(*map(Path,sys.argv[1:]))
