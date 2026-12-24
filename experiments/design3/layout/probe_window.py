# SPDX-License-Identifier: Apache-2.0
"""Bound the scratch route used to choose repairs. Verify both real step configs."""
from pathlib import Path
import subprocess
import sys

import dev4
from dev4 import dump, fingerprint, load, require, digest
import grt_profile as profile

PLUGIN = "src/librelane_plugin_mimic_repair.py"
BLOB = "5503fdd6485c559dc150712dce3ea81b7c444ff2"

DECLARATION = '''    config_vars += [
        Variable("MIMIC_PROBE_END_ITERATION", int, "Last iteration of the temporary repair measurement.")
    ]

    def measurement(self, state):
        stop = self.config["MIMIC_PROBE_END_ITERATION"]
        if self.config["DRT_OPT_ITERS"] != 60 or stop != 9:
            raise StepError("Unexpected iteration limits")
        if self.config["DRT_ANTENNA_REPAIR_ITERS"] != 6:
            raise StepError("Unexpected antenna iteration limit")
        trial = OpenROAD.DetailedRouting(self.config, state, DRT_OPT_ITERS=stop)
        control = OpenROAD.DetailedRouting(self.config, state)
        expected = dict(control.config)
        expected["DRT_OPT_ITERS"] = stop
        if dict(trial.config) != expected or control.config["DRT_OPT_ITERS"] != 60:
            raise StepError("Changed the final route or an unrelated setting")
        return trial

'''


def render(src):
    places = [
        ("    def probe(self, state, build):", DECLARATION+"    def probe(self, state, build):"),
        ("            step = cls(self.config, state)",
         "            step = (self.measurement(state) if cls is OpenROAD.DetailedRouting\n"
         "                    else cls(self.config, state))"),
        ("                routed = state  # before removing obstructions, filling and extracting",
         '                (Path(self.step_dir)/"probe-drt.json").write_bytes(\n'
         '                    (directory/"config.json").read_bytes())\n'
         '                routed = state  # before removing obstructions, filling and extracting'),
    ]
    for old,new in places:
        require(src.count(old)==1, "Changed probe source")
        src = src.replace(old,new)
    compile(src,PLUGIN,"exec")
    return src


def install(chip,evidence):
    cfg = load(chip/"src/config_merged.json")
    dev4.validate(cfg,classify=True)
    require(profile.identify(cfg)==profile.PROBE and
            (evidence/"variant.txt").read_text().strip()=="e1" and
            cfg["PL_TARGET_DENSITY_PCT"]==49, "Wrong request")
    current = fingerprint(chip)
    previous = evidence/"flow-inputs-before-probe.json"
    require(current==load(evidence/"flow-inputs.json") and not previous.exists()
            and dev4.SETUP in current and dev4.GUIDE in current, "Incorrect build stage")
    path = chip/PLUGIN
    observed = subprocess.check_output(["git","hash-object","--no-filters",str(path)],text=True)
    require(observed.strip()==BLOB,"Expected the pinned repair plugin")
    path.write_text(render(path.read_text()))
    updated = fingerprint(chip)
    require(updated==current|{PLUGIN:digest(path)} and updated!=current, "Unexpected flow change")
    (evidence/"flow-inputs.json").rename(previous)
    dump(evidence/"flow-inputs.json",updated)


def compare(probe,final):
    require(final["DRT_OPT_ITERS"]==60 and final["DRT_ANTENNA_REPAIR_ITERS"]==6 and
            final["DRT_ANTENNA_REPAIR_MARGIN"]==15 and
            final["meta"]["step"]=="OpenROAD.DetailedRouting", "Wrong final settings")
    require(probe==dict(final,DRT_OPT_ITERS=9),"Different detailed step controls")


def verify(evidence,run):
    raw = load(evidence/"config_merged.json")
    require(raw[profile.LIMIT]==9 and profile.identify(raw)==profile.PROBE, "Unexpected profile")
    before, = run.glob("*-project-repairrouting/probe-drt.json")
    after, = run.glob("*-openroad-detailedrouting/config.json")
    compare(load(before),load(after))
    require(load(after.with_name("state_out.json"))["metrics"]["route__drc_errors"]==0,
            "Detailed routing incomplete or still has errors")


if __name__=="__main__":
    install(*map(Path,sys.argv[1:]))
