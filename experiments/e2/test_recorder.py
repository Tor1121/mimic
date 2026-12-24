# SPDX-License-Identifier: Apache-2.0
"""Replay one real extraction with the new hook. Run in the pinned dev4 image."""
import hashlib
import json
from pathlib import Path
import sys


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def replay(chip, result):
    from librelane import __version__
    from librelane.common import Toolbox
    from librelane.steps import OpenROAD
    import verif.layout.repair
    from src.librelane_plugin_mimic_repair import RepairRouting
    root = chip / "runs/wokwi"
    first, = root.glob("*-openroad-stapostpnr")
    repair, = root.glob("*-project-repairrouting")
    state = first / "state_in.json"
    pdk = read(root / "resolved.json")["PDK_ROOT"]
    need(__version__ == "3.1.0.dev4" and not result.exists(), "Need dev4 and a fresh path")
    original = OpenROAD.STAPostPNR.load(first / "config.json", state, pdk)
    parent = RepairRouting.load(repair / "config.json", repair / "state_in.json", pdk)
    hook = Path(verif.layout.repair.__file__).with_name("corner.tcl")
    config = parent.config.copy(STA_EXTRA_CORNER_TCL_FILE=str(hook))
    step = OpenROAD.STAPostPNR(config, original.state_in.result())
    expected = dict(original.config)
    need(expected["STA_EXTRA_CORNER_TCL_FILE"] is None, "Expected an uninstrumented input")
    expected["STA_EXTRA_CORNER_TCL_FILE"] = str(hook)
    need(dict(step.config) == expected, "Unexpected STA configuration change")
    run = result / "runs/wokwi"
    dest = run / "09-openroad-stapostpnr"
    run.mkdir(parents=True)
    step.start(toolbox=Toolbox(str(result / "tmp")), step_dir=str(dest))
    check(chip, result)


def check(chip, result):
    from verif.layout.strength import choose
    first, = (chip / "runs/wokwi").glob("*-openroad-stapostpnr")
    run = result / "runs/wokwi"
    dest = run / "09-openroad-stapostpnr"
    need(read(first / "state_in.json") == read(dest / "state_in.json"), "Different input")
    timed = read(first / "state_out.json")
    metrics = timed["metrics"]
    need(metrics == read(dest / "state_out.json")["metrics"], "Different timing metrics")
    rows = {}
    for c in read(first / "config.json")["STA_CORNERS"]:
        rows[c] = {}
        for name in ("max.rpt", "min.rpt", "skew.max.rpt", "skew.min.rpt", "clock.rpt", "checks.rpt"):
            h = sha(dest / c / name)
            need(h == sha(first / c / name), "Changed timing report " + c + "/" + name)
            rows[c][name] = h
        rows[c]["resolved.sdc"] = sha(dest / c / "resolved.sdc")
    need(len(rows) == 3, "Missing corner")
    for key, path in (("nl", timed["nl"]), ("spef/nom", timed["spef"]["nom_*"])):
        link = run / "final" / key / Path(path).name
        link.parent.mkdir(parents=True, exist_ok=True)
        if not link.exists():
            link.symlink_to(path)
        need(link.is_symlink() and link.resolve() == Path(path), "Different sizing input")
    changes = choose(result, follow=True)
    receipt = dict(scope="Recorder replay only. No new route.", metrics=len(metrics), reports=rows,
                   source_state=sha(first / "state_out.json"), observed_state=sha(dest / "state_out.json"),
                   changes=changes)
    with (result / "recorder.json").open("x") as f:
        print(json.dumps(receipt, indent=2), file=f)
    print(len(metrics), "metrics, 18 matching reports,", len(changes), "sizing candidates")


if __name__ == "__main__":
    mode, parent, fresh = sys.argv[1:]
    {"replay": replay, "check": check}[mode](Path(parent).resolve(), Path(fresh).resolve())
