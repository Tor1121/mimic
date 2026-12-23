# SPDX-License-Identifier: Apache-2.0
"""Use the measured pre-fill checkpoint in the original offline dev4 worker.

The measured pass and its checks remain in place throughout this operation.
Only a new step directory is written. No trial metrics enter the resumed flow.
"""
import json
from pathlib import Path
import sys

from librelane import __version__
from librelane.common import Toolbox
from librelane.steps import OpenROAD

from drive_verify import check_fill, inspect, load, require, sha

CHIP = Path.cwd()
BOX = Path(__file__).resolve().parent
RUN = CHIP / "runs/wokwi"
sys.path.insert(0, str(CHIP))
from src.librelane_plugin_mimic_repair import RepairRouting, SplitLongNets
from verif.layout.electrical import cells


def inputs():
    require(__version__ == "3.1.0.dev4" and BOX.parent == CHIP.resolve(), "Unexpected worker")
    plan = load(BOX / "plan.json")
    require(sha(BOX / "drive.tcl") == plan["drive"]["script_sha256"], "Wrong drive patch")
    config = load(RUN / "resolved.json")
    require(sha(RUN / "resolved.json") == plan["resolved"] and
            config["PL_TARGET_DENSITY_PCT"] == plan["parent"]["density"] and
            config["CTS_APPLY_NDR"] == "none" and config["GRT_OVERFLOW_ITERS"] == 50,
            "Different placement or clock policy")
    pdk = config["PDK_ROOT"]
    repair, = RUN.glob("*-project-repairrouting")
    drt, = RUN.glob("*-openroad-detailedrouting")
    sta, = RUN.glob("*-openroad-stapostpnr")
    require(sha(sta / "state_out.json") == plan["parent"]["sta_sha256"] and
            sha(drt / "state_out.json") == plan["parent"]["routing"]["state_sha256"],
            "Different route")
    timing = load(sta / "state_out.json")
    require(sha(timing["nl"]) == plan["sizing"]["inputs"]["nl"] and
            sha(timing["spef"]["nom_*"]) == plan["sizing"]["inputs"]["spef"] and
            sha(load(sta / "config.json")["FALLBACK_SDC"]) == plan["sizing"]["inputs"]["sdc"],
            "Different selection inputs")
    original = load(drt / "state_out.json")
    require({k: sha(original[k]) for k in plan["pre_fill"]} == plan["pre_fill"], "Earlier views changed")
    nl, measured = ({i: (c, p) for i, c, p in cells(Path(s["nl"]).read_text())} for s in (original, timing))
    fill = check_fill(nl, measured)
    print("Matched", len(nl), "routed cells and", fill, "fill cells", flush=True)
    step = Drive.load(repair / "config.json", drt / "state_in.json", pdk)
    old = RepairRouting.load(repair / "config.json", repair / "state_in.json", pdk)
    require(dict(step.config) == dict(old.config), "Repair configuration")
    previous = OpenROAD.DetailedRouting.load_finished(str(drt), pdk)
    candidate = OpenROAD.DetailedRouting(step.config, previous.state_in.result())
    require(dict(candidate.config) == dict(previous.config), "Detailed routing configuration")
    require(sha(drt / "state_in.json") == sha(repair / "state_out.json"), "Routing input")
    step.routed = previous.state_out
    return step, plan, drt


class DataSplit(SplitLongNets):
    def get_script_path(self):
        return str(BOX / "drive.tcl")


class Drive(RepairRouting):
    def run(self, state_in, **kwargs):
        plan = load(BOX / "plan.json")
        require(self.config["STD_CELL_LIBRARY"] == "sg13cmos5l_stdcell", "Wrong cell library")
        split = DataSplit(self.config, self.routed, **plan["options"])
        output = Path(self.step_dir)
        result = split.start(toolbox=self.toolbox, step_dir=str(output / "apply"))
        old = load(output / "apply/state_in.json")
        new = load(output / "apply/state_out.json")
        check = inspect(CHIP, plan, old, new)
        (output / "checked.json").write_text(json.dumps(check, indent=2) + "\n")
        # Preserve the unaltered state from before the first detailed route.
        # The next outer route, extraction and checkers compute their own counts.
        return {key: result[key] for key in self.outputs}, {}


def run(action):
    step, plan, drt = inputs()
    if action == "check":
        print("Matched the original dev4 configuration and measured views.")
        return
    directory = BOX / "result"
    require(action == "apply" and not directory.exists(), "Expected a new measurement")
    step.start(toolbox=Toolbox(str(RUN / "tmp")), step_dir=str(directory))
    before = load(drt / "state_in.json")
    after = load(directory / "state_out.json")
    applied = load(directory / "apply/state_out.json")
    require(load(directory / "state_in.json") == before, "Different starting state")
    require(load(directory / "apply/state_in.json") == load(drt / "state_out.json"), "Different route input")
    require(after == {**before, **{k: applied[k] for k in plan["pre_fill"]}},
            "Changes outside the five design views")
    print((directory / "checked.json").read_text())


if __name__ == "__main__":
    run(*sys.argv[1:])
