"""Repeat the grid check on the *final* database without inheriting prior counts."""
import argparse
import gzip
import json
from pathlib import Path
import shutil

if __package__:
    from .stage import read, sha
else:
    from stage import read, sha

COUNT = "design__power_grid_violation__count"


def is_dev4(run):
    config = run / "resolved.json"
    return config.exists() and json.loads(read(config)).get("meta", {}).get("librelane_version") == "3.1.0.dev4"


def views(run):
    ir, = run.glob("[0-9]*-openroad-irdropreport")
    expected = "openroad-irdropreport" if is_dev4(run) else "mimic-openroad-irdropreport"
    if ir.name.split("-", 1)[1] != expected:
        raise ValueError("IR step and flow version differ")
    sta, = run.glob("*-openroad-stapostpnr")
    state = json.loads(read(ir / "state_out.json"))
    timed = json.loads(read(sta / "state_out.json"))
    if timed != json.loads(read(ir / "state_in.json")):
        raise ValueError("Different timing and IR inputs")
    archive = run.parent / "raw-checksums"
    saved = {}
    if archive.exists():
        for line in archive.read_text().splitlines():
            digest, key = line.split("  ", 1)
            saved[key] = digest
    for key in ("odb", "sdc"):
        if state[key] != timed[key]:
            raise ValueError(f"The IR step changed {key}")
        old = Path(timed[key])
        name = str(old).split("/runs/" + run.name + "/")[-1]
        file = run / "final" / key / old.name
        digest = saved.get("runs/" + run.name + "/" + name)
        if digest is None:
            digest = sha(run / name)
        yield key, file, digest


def prepare(run, destination):
    destination.mkdir()
    # Only the layout and constraints cross the boundary. In particular
    # the earlier zero in the violation counter must not be carried over.
    state = {"metrics": {}}
    for key, source, digest in views(run):
        target = destination / source.name
        if source.is_file():
            shutil.copyfile(source, target)
        else:
            with gzip.open(str(source) + ".gz", "rb") as src, target.open("xb") as dst:
                shutil.copyfileobj(src, dst)
        if sha(target) != digest:
            raise ValueError(f"{key} differs from the timing input")
        state[key] = str(target.resolve())
    path = destination / "state.json"
    path.write_text(json.dumps(state, indent=2) + "\n")
    return path


def check(run, grid):
    dev4 = is_dev4(run)
    if dev4 != is_dev4(grid):
        raise ValueError("Grid and route versions differ")
    name = "mimic-checkpowergrid" if dev4 else "mimic-sramcheckpowergrid"
    step, = grid.glob("*-mimic-*checkpowergrid")
    if step.name.split("-", 1)[1] != name:
        raise ValueError("Unexpected grid step")
    before = json.loads(read(step / "state_in.json"))
    after = json.loads(read(step / "state_out.json"))
    if before["metrics"]:
        raise ValueError("Expected a new measurement with no prior counts")
    record = {}
    for key, _, digest in views(run):
        if before[key] != after[key] or sha(Path(before[key])) != digest:
            raise ValueError("The grid check must use exactly the routed views")
        record[key + "_sha256"] = digest
    log = read(step / (name + ".log")).decode()
    for line in ("Using the SRAM check master", "Restored the foundry master"):
        if (dev4 and line in log) or (not dev4 and line not in log):
            raise ValueError(line)
    metrics = after["metrics"]
    for net in ("VPWR", "VGND"):
        report = read(step / f"{net}-grid-errors.rpt")
        if report.strip() or f"All shapes on net {net} are connected." not in log:
            raise ValueError(f"Check the supply shapes on {net}")
        record[net] = metrics[COUNT + "__net:" + net]
    record["grid"] = metrics[COUNT]
    if record["grid"] or record["VPWR"] or record["VGND"]:
        raise ValueError("Grid check failed")
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "check"))
    parser.add_argument("run", type=Path, help="routed run including its IR report")
    parser.add_argument("path", type=Path, help="new input directory or finished grid run")
    args = parser.parse_args()
    if args.action == "prepare":
        print(prepare(args.run, args.path))
    else:
        print(json.dumps(check(args.run, args.path), indent=2))
