# SPDX-License-Identifier: Apache-2.0
"""Repeat both dev4 supply checks on the final database with no inherited counters."""
from argparse import ArgumentParser
import json
from pathlib import Path
import re
import shutil

from dev4 import GRID, digest, dump, load, require

NETS = ("VPWR", "VGND")
STEP = "mimic-checkpowergrid"
REJECT = ("PSM-0025", "PSM-0043", "PSM-0069", "Grid check for ", "SRAM check master",
          "mimic_check.lef", "MIMIC_CHECK_LEF", "Restored the foundry master")


def current(run):
    sta, = run.glob("*-openroad-stapostpnr")
    ir, = run.glob("*-openroad-irdropreport")
    timed = load(sta / "state_out.json")
    require(timed == load(ir / "state_in.json"), "Different timing and IR inputs")
    reported = load(ir / "state_out.json")
    # restore.track binds each runner path to the original STA and final
    # manifests. The old runner may be gone, or another job may occupy its
    # original path. Never resolve a restored path on the current machine.
    archive = run.parent / "raw-checksums"
    saved = {}
    if archive.is_file():
        for line in archive.read_text().splitlines():
            value, name = line.split("  ", 1)
            require(name not in saved and re.fullmatch("[0-9a-f]{64}", value),
                    "Invalid timing manifest")
            saved[name] = value
    for key in ("odb", "sdc"):
        require(timed[key] == reported[key], f"IR changed {key}")
        source = Path(timed[key])
        final = run / "final" / key / source.name
        if archive.is_file():
            prefix = f"runs/{run.name}/"
            expected = saved.get(prefix + timed[key].split("/" + prefix)[-1])
            require(expected is not None, f"Missing timed {key} digest")
        else:
            expected = digest(source)
        require(expected == digest(final), f"Final {key} differs from timing")
        yield key, final


def prepare(run, private):
    private.mkdir()
    state = {"metrics": {}}
    for kind, source in current(run):
        saved = private / source.name
        shutil.copyfile(source, saved)
        require(digest(source) == digest(saved), "Changed grid input")
        state[kind] = str(saved.resolve())
    dump(private / "state.json", state)


def rail(log, net):
    require(not any(s in log for s in REJECT), "Unexpected grid diagnostic or LEF change")
    require(f"All shapes on net {net} are connected." in log, f"Missing connection result for {net}")


def check_grid(step, *, fresh):
    before, after = (load(step / name) for name in ("state_in.json", "state_out.json"))
    if fresh:
        require(before["metrics"] == {}, "Inherited grid metrics")
    log = (step / (STEP + ".log")).read_text()
    require(not re.search(r"(?m)^\s*\[ERROR", log), "Grid error")
    for key in ("odb", "sdc"):
        require(before[key] == after[key], "Grid altered " + key)
    metrics = after["metrics"]
    counts = {"grid": metrics[GRID]}
    for net in NETS:
        rail(log, net)
        require(f"Mimic.CheckPowerGrid finished {net}" in log, "Missing completion")
        require(not (step / (net + "-grid-errors.rpt")).read_bytes().strip(), "Grid report not empty")
        counts[net] = metrics[GRID + "__net:" + net]
    require(all(type(v) is int and v == 0 for v in counts.values()), "Grid violations")
    return counts


def check(run, grid):
    step, = grid.glob("*-" + STEP)
    result = check_grid(step, fresh=True)
    inputs = load(step / "state_in.json")
    for key, final in current(run):
        value = digest(final)
        require(digest(Path(inputs[key])) == value, "Incorrect grid input " + key)
        result[key + "_sha256"] = value
    return result


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("prepare", "check"))
    p.add_argument("run", type=Path)
    p.add_argument("path", type=Path)
    a = p.parse_args()
    if a.action == "prepare":
        prepare(a.run, a.path)
    else:
        print(json.dumps(check(a.run, a.path), indent=2, sort_keys=True))
