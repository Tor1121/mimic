# SPDX-License-Identifier: Apache-2.0
"""Run only the dev4 extraction and marker check against a saved C2 layout."""
from argparse import ArgumentParser
from decimal import Decimal
import json
from pathlib import Path
import subprocess
import sys

from librelane import __version__
from librelane.common import Toolbox, Path as View
from librelane.config import Config
from librelane.flows import Flow
from librelane.plugins import discovered_plugins  # noqa: F401
from librelane.state import State
from librelane.steps.checker import IllegalOverlap
from librelane.steps.magic import SpiceExtraction

from cases import GEOMETRY, HERE, KIND, feedback, projection
sys.path.insert(0, str(HERE.parent))
from dev4 import PDK, VERSION, digest, dump, kit, load, require, validate  # noqa: E402
from macro_feedback import inspect, METRIC  # noqa: E402


def damaged(folder, design, markers, n):
    """Use actual extraction output followed by a single bad command."""
    checks = {}
    a = (1600, 59500, 1800, 59600)
    for name, extra, message in (
            ("kind", feedback(a, kind=KIND.replace("obsm4", "obsm3")), "another kind"),
            ("outside", feedback((1600, 69000, 1800, 69200)), "outside every macro"),
            ("off", feedback((2200, 59500, 2400, 59600)), "not inside one supply stripe"),
            ("metal", feedback((1600, 40000, 1800, 41000)), "on a real shape of the macro")):
        source = folder/(name+".txt")
        source.write_bytes(markers.read_bytes() + extra.encode())
        try:
            inspect(Path("verif/layout"), design, source, n+1)
        except ValueError as e:
            lines = str(e).splitlines()
            require(lines[0] == "macro_supply.py overlaps failed" and len(lines) == 3 and
                    lines[1].startswith(f"{n+1} overlap entries,") and lines[2].startswith("FAIL:") and
                    message in lines[2], str(e))
            checks[name] = lines[2]
        else:
            raise ValueError("Accepted "+name)
    return checks


def extract(pdk, physical, folder):
    require(__version__ == VERSION, "Expected "+VERSION)
    version = subprocess.check_output(["magic", "--version"], text=True).strip()
    require(version == "8.3.677", "Expected the dev4 release version of Magic")
    meta = Config.get_meta("src/config_merged.json")
    flow = Flow.factory.get(meta.flow).Substitute(meta.substituting_steps)
    config = flow(["src/config_merged.json"], pdk_root=str(pdk), pdk=PDK, scl=None, pad=None).config
    validate(json.loads(config.dumps()), resolved=True, classify=True)
    require(not config["MAGIC_EXT_USE_GDS"] and SpiceExtraction in flow.Steps and
            IllegalOverlap in flow.Steps and IllegalOverlap.metric_name == METRIC, "Wrong steps")
    tools = kit(pdk)["toolchain"]
    old = load(HERE.parent/"evidence/c2-40.json")
    stage = Path("../evidence/stage.txt").read_text()
    require("Design 3 tree "+old["staged_tree"] in stage and
            "Design 3 src/ "+old["source"] in stage, "Wrong design")
    views = {}
    for fmt in ("def", "gds"):
        path, = (physical/fmt).glob("*."+fmt)
        require(digest(path) == old["reported_views"][fmt], "Different "+fmt)
        views[fmt] = View(str(path))
    design = Path(views["def"])
    require(projection(design) == GEOMETRY.read_text(), "Different placement")

    box = Toolbox(tmp_dir=str(folder/"tmp"))
    out = folder/"extract"
    step = SpiceExtraction(config=config, state_in=State(views))
    state = step.start(toolbox=box, step_dir=str(out))
    after = IllegalOverlap(config=config, state_in=state).start(
        toolbox=box, step_dir=str(folder/"check"))
    n = state.metrics[METRIC]
    require(type(n) is int and n == after.metrics[METRIC], "Changed count")
    require(Decimal((out/"cif_scale.txt").read_text()) == Decimal("0.005"), "Different scale")
    require(Path(state["spice"]).stat().st_size > 0, "Missing SPICE")
    markers = out/"feedback.txt"
    report = inspect(Path("verif/layout"), design, markers, n)
    require(digest(design) == old["reported_views"]["def"], "DEF changed")
    return dict(scope="extraction only", layout="C2 40% requested, 48% start, 3.1.0rc1",
                extraction=VERSION, magic=version, pdk=tools["pdk"], lef=tools["lef_sha256"],
                spice_sha256=digest(Path(state["spice"])),
                checked=report, rejected=damaged(folder, design, markers, n))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("pdk", type=Path)
    parser.add_argument("physical", type=Path)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    args.folder.mkdir()
    report = extract(args.pdk.resolve(), args.physical.resolve(), args.folder.resolve())
    dump(args.folder/"result.json", report)
    print(json.dumps(report, indent=2))
