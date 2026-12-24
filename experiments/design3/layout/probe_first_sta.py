# SPDX-License-Identifier: Apache-2.0
"""Reopen dev4's drt-run-0 and measure it before antenna repair, for diagnosis only."""
from argparse import ArgumentParser
from decimal import Decimal
import gzip
from hashlib import sha256
import json
from pathlib import Path

import probe_first as first
from probe_first import require


def read(path):
    return json.loads(path.read_bytes(), parse_float=Decimal)


def unpack(archive, target):
    """A fresh local directory, no writes to the source run or its copy."""
    receipt = read(archive/"capture.json")
    variant = receipt["variant"]
    require(archive.name == variant+"-post.first" and receipt["drt_script"] == first.SCRIPT,
            "Different first pass")
    names = {"odb", "drc", "config", "resolved", "state", "guides", "commands"}
    require(receipt["files"].keys() == names, "Incomplete first pass")
    target.mkdir()
    for key, part in receipt["files"].items():
        size, digest = 0, sha256()
        with gzip.open(archive/(key+".gz"),"rb") as src, (target/key).open("xb") as dest:
            for data in iter(lambda:src.read(1<<20), b""):
                digest.update(data)
                size += len(data)
                dest.write(data)
        require(size == part["bytes"] and digest.hexdigest() == part["sha256"],
                "Corrupt capture "+key)
    cfg, native = (json.loads((target/k).read_bytes()) for k in ("resolved","config"))
    first.check_config(cfg,native,variant)
    post = archive.with_name(variant+"-post")
    require(read(target/"resolved") == read(post/"resolved.json"), "Different resolved configuration")
    project = post/"06-project-repairrouting"
    state = read(target/"state")
    require(state == read(target/"guides") == read(project/"guides/state_out.json"),
            "Wrong guide input")
    inputs = {k:Path(v["source"]) for k,v in receipt["files"].items()}
    step = inputs["state"].parent
    require(step.name == "01-openroad-detailedrouting" and step.parents[2].name.startswith("tmp")
            and step.parents[3] == project and step.parent.name == "wokwi"
            and step.parent.parent.name == "runs" and inputs["config"] == step/"config.json"
            and inputs["commands"] == step/"COMMANDS" and inputs["state"] == step/"state_in.json"
            and inputs["guides"] == project/"guides/state_out.json"
            and inputs["resolved"] == post/"resolved.json", "Different step")
    for ext in ("odb","drc"):
        require(inputs[ext] == step/"drt-run-0"/(cfg["DESIGN_NAME"]+"."+ext),
                "Not the first detailed pass")
    require((target/"odb").stat().st_size>0 and
            (target/"commands").read_text().count("/openroad/drt.tcl") == 1,
            "Missing detailed route")
    return project, variant


def measure(project, work):
    import librelane
    from librelane.common import Toolbox, Path as View
    from librelane.config import Config
    from librelane.state import State
    from librelane.steps import OpenROAD, Odb
    from librelane.steps.openroad import OpenROADStep

    class ExportFirst(OpenROADStep):
        id = "Mimic.ExportFirst"
        name = "Read back first detailed pass"
        def get_script_path(self):
            return str(Path(__file__).with_name("export_first.tcl"))

    script = Path(librelane.__file__).parent/"scripts/openroad/drt.tcl"
    require(sha256(script.read_bytes()).hexdigest()==first.SCRIPT, "Different router")
    steps = (ExportFirst, Odb.RemoveRoutingObstructions, OpenROAD.CheckAntennas,
             Odb.ReportDisconnectedPins, Odb.ReportWireLength, OpenROAD.FillInsertion,
             Odb.CellFrequencyTables, OpenROAD.RCX, OpenROAD.STAPostPNR)
    variables = {v.name:v for s in steps for v in s.get_all_config_variables()}
    full = read(project/"config.json")
    require(full["meta"]["librelane_version"] == "3.1.0.dev4" and
            full["meta"]["step"] == "Project.RepairRouting", "Different repair step")
    cfg = {k:full[k] for k in variables}
    config,_ = Config.load(config_in=cfg, flow_config_vars=list(variables.values()),
                           design_dir=cfg["DESIGN_DIR"], pdk_root=cfg["PDK_ROOT"],
                           _load_pdk_configs=False)
    state = State.loads((work/"input/state").read_text())
    before = read(work/"input/state")
    db = str(work/"input/odb")
    state = State(state, overrides={"odb":View(db)}, metrics=state.metrics)
    require(json.loads(state.dumps(),parse_float=Decimal) == before|{"odb":db},
            "First-pass handover changed another input")
    toolbox = Toolbox(str(work/"tmp"))
    for i,cls in enumerate(steps,1):
        step = cls(config=config, state_in=state)
        actual = json.loads(step.config.dumps(),parse_float=Decimal)
        require(all(v==full[k] for k,v in actual.items() if k!="meta"),
                "Changed configuration at "+cls.id)
        folder = work/f"{i:02}-{cls.id.lower().replace('.', '-')}"
        state = step.start(toolbox=toolbox,step_dir=str(folder))
    return state


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("first",type=Path)
    p.add_argument("output",type=Path)
    args = p.parse_args()
    work = args.output.resolve()
    require(not work.is_relative_to(args.first.resolve().parent), "Use a separate work directory")
    work.mkdir()
    project, variant = unpack(args.first.resolve(),work/"input")
    result = measure(project,work)
    print("First-pass diagnostic only",variant)
    for k,v in sorted(result.metrics.items()):
        if "__ws__corner:" in k or "skew__worst_" in k or "antenna__violating" in k:
            print(k,v)
