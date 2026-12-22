# SPDX-License-Identifier: Apache-2.0
"""Run dev4's ordinary grid check again using only the final timed views."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys


def load(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def check_grid(step):
    metrics = load(step / "state_out.json")["metrics"]
    log = (step / "mimic-checkpowergrid.log").read_text()
    key = "design__power_grid_violation__count"
    result = {"grid": metrics[key]}
    for net in ("VPWR", "VGND"):
        report = (step / f"{net}-grid-errors.rpt").read_text()
        if report.strip() or f"All shapes on net {net} are connected." not in log:
            raise ValueError(f"Check the supply shapes on {net}")
        result[net] = metrics[f"{key}__net:{net}"]
    if any(value != 0 for value in result.values()):
        raise ValueError(result)
    return result


def run(action):
    root = Path("runs/wokwi")
    sta, = root.glob("*-openroad-stapostpnr")
    ir, = root.glob("*-openroad-irdropreport")
    timed = load(sta / "state_out.json")
    if timed != load(ir / "state_in.json"):
        raise ValueError("Different timing and IR inputs")
    power = load(ir / "state_out.json")
    source = Path("grid-input").resolve()
    state = {"metrics": {}}
    if action == "prepare":
        source.mkdir()
    hashes = {}
    for key in ("odb", "sdc"):
        original = Path(timed[key])
        final = root / "final" / key / original.name
        if timed[key] != power[key] or digest(final) != digest(original):
            raise ValueError(f"Wrong {key} from final layout")
        dest = source / original.name
        if action == "prepare":
            shutil.copyfile(final, dest)
        if digest(dest) != digest(original):
            raise ValueError(f"Changed grid input {key}")
        state[key] = str(dest)
        hashes[key] = digest(dest)
    if action == "prepare":
        (source / "state.json").write_text(json.dumps(state, indent=2))
        return
    step, = Path("runs/grid").glob("*-mimic-checkpowergrid")
    before = load(step / "state_in.json")
    after = load(step / "state_out.json")
    if before["metrics"] or any(state[k] != before[k] or before[k] != after[k] for k in hashes):
        raise ValueError("Grid recheck inherited metrics or changed inputs")
    print(json.dumps(dict(check_grid(step), sha256=hashes), indent=2))


if __name__ == "__main__":
    run(sys.argv[1])
