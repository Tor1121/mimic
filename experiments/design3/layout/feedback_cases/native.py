# SPDX-License-Identifier: Apache-2.0
"""Use the installed dev4 feedback reader and overlap step, then require geometry."""
from argparse import ArgumentParser
from decimal import Decimal
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from librelane import __version__
from librelane.common import DRC, Toolbox
from librelane.config import Config
from librelane.flows import Flow
from librelane.plugins import discovered_plugins  # noqa: F401
from librelane.state import State
from librelane.steps.checker import IllegalOverlap

from cases import GEOMETRY, HERE, KIND, feedback, historical, require

sys.path.insert(0, str(HERE.parent))
from dev4 import PDK, VERSION, validate  # noqa: E402
from macro_feedback import inspect, METRIC  # noqa: E402


def inputs():
    old = feedback(*historical())
    a = (1600, 59500, 1800, 59600)
    yield "empty", "", 0, None
    yield "historic", old, 14, None
    yield "repeat", feedback(a, a), 2, None
    for name, marker, error in (
            ("kind", feedback(a, kind=KIND.replace("obsm4", "obsm3")), "another kind"),
            ("outside", feedback((1600, 69000, 1800, 69200)), "outside every macro"),
            ("off", feedback((2200, 59500, 2400, 59600)), "not inside one supply stripe"),
            ("metal", feedback((1600, 40000, 1800, 41000)), "on a real shape of the macro"),
            ("edge", feedback((1600, 58955, 1800, 59600)), "touches real metal")):
        yield name, old + marker, 15, error
    # This warning is not counted by the native step, even with 14 other boxes.
    yield "different", old + feedback(a, kind="Another extraction error"), 14, "another kind"


def run(pdk):
    require(__version__ == VERSION, "Expected "+VERSION)
    source = "src/config_merged.json"
    meta = Config.get_meta(source)
    flow = Flow.factory.get(meta.flow).Substitute(meta.substituting_steps)
    loaded = flow([source], pdk_root=str(pdk.resolve()), pdk=PDK, scl=None, pad=None)
    config = loaded.config
    validate(json.loads(config.dumps()), resolved=True, classify=True)
    require(IllegalOverlap in flow.Steps and IllegalOverlap.metric_name == METRIC,
            "Wrong overlap step")
    results = {}
    with TemporaryDirectory() as tmp:
        temp = Path(tmp)
        box = Toolbox(tmp_dir=str(temp / "scratch"))
        for name, text, expected, error in inputs():
            saved = temp / (name+".txt")
            saved.write_text(text)
            with saved.open() as stream:
                drc, boxes = DRC.from_magic_feedback(stream, Decimal("0.005"), config["DESIGN_NAME"])
            count = sum(len(v.bounding_boxes) for v in drc.violations.values()
                        if "Illegal overlap" in v.description)
            require(count == expected and boxes == text.count("feedback add"), "Parsing "+name)
            before = State(metrics={METRIC: count})
            step = IllegalOverlap(config=config, state_in=before)
            after = step.start(toolbox=box, step_dir=str(temp/name))
            reread = json.loads((temp/name/"state_out.json").read_text())
            require(after.metrics[METRIC] == count == reread["metrics"][METRIC],
                    "Changed count "+name)
            try:
                report = inspect(Path("verif/layout"), GEOMETRY, saved, count)
            except ValueError as exc:
                if not error or error not in str(exc):
                    raise
            else:
                require(not error and report["entries"] == count, "Unrejected "+name)
            results[name] = dict(boxes=boxes, metric=count, rejected=bool(error))
    return dict(version=VERSION, cases=results)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("pdk", type=Path)
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    result = run(args.pdk)
    with args.receipt.open("x") as f:
        f.write(json.dumps(result, indent=2, sort_keys=True)+"\n")
    print("Passed", len(result["cases"]), "dev4 checks")
