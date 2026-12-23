# SPDX-License-Identifier: Apache-2.0
"""Run dev4 grid, RC extraction and native IR on an archived routed DEF only."""
from argparse import ArgumentParser
import json
import os
from pathlib import Path
import sys

from librelane import __version__
from librelane.common import Toolbox, Path as View
from librelane.config import Config
from librelane.flows import Flow
from librelane.plugins import discovered_plugins  # noqa: F401
from librelane.state import State, DesignFormat
from librelane.steps import OpenROAD
from librelane.steps.openroad import OpenROADStep

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from dev4 import PDK, VERSION, digest, dump, kit, load, require, validate
import grid


class ReadDEF(OpenROADStep):
    id="Mimic.ReadArchivedDEF"
    inputs=[DesignFormat.DEF]
    outputs=[DesignFormat.ODB]

    def get_script_path(self):
        return str(HERE/"import_def.tcl")


def verify(pdk,design,sdc,out,prepare):
    require(__version__==VERSION,"Use "+VERSION)
    tool=kit(pdk)["toolchain"]
    old=load(HERE.parent/"evidence/c2-40.json")
    stage=Path("../evidence/stage.txt").read_text()
    require("Design 3 tree "+old["staged_tree"] in stage and
            "Design 3 src/ "+old["source"] in stage,"Different source")
    for key,path in (("def",design),("sdc",sdc)):
        require(digest(path)==old["reported_views"][key],"Different "+key)
    meta=Config.get_meta("src/config_merged.json")
    flow=Flow.factory.get(meta.flow).Substitute(meta.substituting_steps)
    config=flow(["src/config_merged.json"],pdk_root=str(pdk),pdk=PDK,scl=None,pad=None).config
    validate(json.loads(config.dumps()),resolved=True,classify=True)
    power,=[step for step in flow.Steps if step.id=="Mimic.CheckPowerGrid"]
    require(OpenROAD.RCX in flow.Steps and OpenROAD.IRDropReport in flow.Steps,"Native steps required")
    views={"def":View(str(design)),"sdc":View(str(sdc))}
    imported=ReadDEF(config,State(views))
    if prepare:
        print(VERSION,tool["pdk"],tool["lef_sha256"],power.id)
        return
    out.mkdir()
    box=Toolbox(tmp_dir=str(out/"tmp"))
    def run(step,folder):
        return step.start(toolbox=box,step_dir=str(out/folder))
    fresh=run(imported,"import")
    db=Path(fresh["odb"])
    db_hash=digest(db)
    views["odb"]=View(str(db))
    checked=run(power(config,State(views)),"grid")
    counts=grid.check_grid(out/"grid",fresh=True)
    rc=run(OpenROAD.RCX(config,checked),"rcx")
    spef={k:digest(Path(v)) for k,v in rc["spef"].items()}
    require(spef and Path(rc["odb"])==db and Path(rc["def"])==design,"Different RCX inputs")
    ir=OpenROAD.IRDropReport(config,rc)
    run(ir,"ir")
    require(load(out/"rcx/state_out.json")==load(out/"ir/state_in.json"),"Different IR input")
    report=out/"ir/irdrop.rpt"
    text=report.read_text()
    for net in grid.NETS:
        grid.rail(text,net)
        require(text.count("analyze_power_grid -net "+net)==1,"No analysis on "+net)
    require(text.count("Worstcase IR drop")==2,"Expected one result per supply")
    require(digest(db)==db_hash and digest(design)==old["reported_views"]["def"]
            and digest(sdc)==old["reported_views"]["sdc"],"Changed inputs")
    result=dict(scope="Supply checks only. Imported C2 DEF, no new placement or timing.",
                original_layout="C2 40% request, 48% start, 3.1.0rc1",
                verification=VERSION,pdk=tool["pdk"],lef=tool["lef_sha256"],
                grid=counts,def_sha256=digest(design),sdc_sha256=digest(sdc),odb_sha256=db_hash,
                spef_sha256=spef,ir_sha256=digest(report))
    dump(out/"control.json",result)
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for arg in ("pdk","design","sdc","out"):
        p.add_argument(arg,type=Path)
    p.add_argument("--prepare",action="store_true")
    a=p.parse_args()
    os.nice(12)
    verify(a.pdk.resolve(),a.design.resolve(),a.sdc.resolve(),a.out.resolve(),a.prepare)
