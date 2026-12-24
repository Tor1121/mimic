# SPDX-License-Identifier: Apache-2.0
"""Rehearse LVS on the same historical C2 view used for the feedback check."""
from argparse import ArgumentParser
import json
from pathlib import Path

from librelane import __version__
from librelane.common import Toolbox, Path as View
from librelane.config import Config
from librelane.flows import Flow
from librelane.plugins import discovered_plugins  # noqa: F401
from librelane.state import State
from librelane.steps import checker, netgen

from extract import HERE, PDK, VERSION, digest, dump, kit, load, require, validate, inspect, METRIC

ERRORS = "design__lvs_error__count"


def compare(pdk, extraction, manifest, schematic, out):
    p = load(extraction/"result.json")
    tools = kit(pdk)["toolchain"]
    require(__version__ == VERSION == p["extraction"] and tools["pdk"] == p["pdk"] and
            tools["lef_sha256"] == p["lef"], "Different extractor or kit")
    archive = load(HERE.parent/"evidence/c2-40.json")
    require(digest(manifest) == archive["manifest_sha256"], "Unexpected route manifest")
    saved = load(manifest)
    state = load(extraction/"check/state_out.json")
    require(state["metrics"][METRIC] == p["checked"]["entries"], "Different overlap count")
    design = Path(state["def"])
    markers = extraction/"extract/feedback.txt"
    require(inspect(Path("verif/layout"), design, markers, state["metrics"][METRIC]) == p["checked"],
            "Different feedback")
    spice = Path(state["spice"])
    inputs = {name: digest(path) for name, path in
              [("def", design), ("gds", Path(state["gds"])), ("pnl", schematic)]}
    require(all(saved[f"final/{name}/{path.name}"] == inputs[name]
                for name, path in [("def", design), ("gds", Path(state["gds"])), ("pnl", schematic)])
            and digest(spice) == p["spice_sha256"], "Crossed design inputs")
    meta = Config.get_meta("src/config_merged.json")
    flow = Flow.factory.get(meta.flow).Substitute(meta.substituting_steps)
    config = flow(["src/config_merged.json"], pdk_root=str(pdk), pdk=PDK, scl=None, pad=None).config
    validate(json.loads(config.dumps()), resolved=True, classify=True)
    require(netgen.LVS in flow.Steps and checker.LVS in flow.Steps, "Missing LVS")
    stage = Path("../evidence/stage.txt").read_text().splitlines()
    require(stage[-2].split()[-1] == archive["staged_tree"], "Different source")
    box = Toolbox(tmp_dir=str(out/"tmp"))
    before = State(State.load(state), overrides={"pnl": View(str(schematic))})
    lvs = netgen.LVS(config=config, state_in=before)
    after = lvs.start(toolbox=box, step_dir=str(out/"lvs"))
    result = checker.LVS(config=config, state_in=after).start(toolbox=box, step_dir=str(out/"check"))
    require(result.metrics[ERRORS] == after.metrics[ERRORS] == 0, "LVS failed")
    reports = out/"lvs/reports"
    raw = load(reports/"lvs.netgen.json")
    require(raw and "Netlists match" in (reports/"lvs.netgen.rpt").read_text(), "Missing match")
    top = raw[-1]
    nets, devices = top["nets"], [dict(row) for row in top["devices"]]
    require(len(nets) == len(devices) == 2 and nets[0] == nets[1] > 0 and
            devices[0] == devices[1] and bool(devices[0]), "Unmatched nets or devices")
    require(digest(spice) == p["spice_sha256"] and digest(schematic) == inputs["pnl"] and
            digest(design) == inputs["def"], "Changed inputs")
    return dict(scope="LVS rehearsal only", layout=p["layout"], extraction=p["extraction"],
                lef=p["lef"], pdk=p["pdk"], manifest=archive["manifest_sha256"],
                spice=p["spice_sha256"], views=inputs, lvs_errors=0, nets=nets[0],
                device_types=len(devices[0]), devices=sum(devices[0].values()),
                entries=p["checked"]["entries"], feedback=p["checked"]["feedback_sha256"])


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("pdk", "extraction", "manifest", "schematic", "out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    args.out.mkdir()
    report = compare(**{k: v.resolve() for k, v in vars(args).items()})
    dump(args.out/"result.json", report)
    print(json.dumps(report, indent=2))
