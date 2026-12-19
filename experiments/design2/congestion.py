"""Identify identical placements before treating a routing failure as shared."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re

from measure import read, settings, step


def congestion(log):
    """Read the last per-layer table from the global router."""
    _, found, table = log.rpartition("Final congestion report:")
    if not found:
        raise ValueError("Missing final congestion report")
    pattern = (r"^(Metal[1-4]|Total)\s+(\d+)\s+(\d+)\s+[\d.]+%"
               r"\s+\d+\s*/\s*\d+\s*/\s*(\d+)\s*$")
    layers = {}
    for layer, available, used, overflow in re.findall(pattern, table, re.M):
        if layer in layers:
            raise ValueError("Duplicate layer in congestion report")
        layers[layer] = dict(resource=int(available), demand=int(used), overflow=int(overflow))
        if layer == "Total":
            break
    if set(layers) != {"Metal1", "Metal2", "Metal3", "Metal4", "Total"}:
        raise ValueError("Incomplete congestion report")
    for key, total in layers["Total"].items():
        if sum(row[key] for layer, row in layers.items() if layer != "Total") != total:
            raise ValueError(f"Wrong {key} total")
    return layers


def inputs(run, state):
    """Use the exact files at the handoff to the repair step, before sizing."""
    result = {}
    for key in ("odb", "def", "nl", "pnl", "sdc"):
        _, sep, rel = state[key].rpartition("/runs/wokwi/")
        if not sep or Path(rel).is_absolute() or ".." in Path(rel).parts:
            raise ValueError("Unrecognized placement file")
        path = run / rel
        if path.is_file():
            stream = path.open("rb")
        elif Path(str(path) + ".gz").is_file():
            stream = gzip.open(str(path) + ".gz", "rb")
        else:
            # Some local runs saved one copy of each view, hashing the
            # originals on export. Verify the bytes against that index.
            hashes = {name: h for h, name in (line.split("  ", 1)
                      for line in (run.parent / "raw-checksums").read_text().splitlines())}
            expected = hashes["runs/wokwi/" + rel]
            candidates = [name for name, h in hashes.items()
                          if h == expected and name.startswith(f"runs/wokwi/final/{key}/")]
            if candidates:
                copy = run / "final" / key / Path(candidates[0]).name
                stream = copy.open("rb") if copy.is_file() else gzip.open(str(copy) + ".gz", "rb")
            else:
                # An interrupted run can have no final directory.
                stream = gzip.open(run.parent / "placement" / (rel + ".gz"), "rb")
            with stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                    raise ValueError("Saved placement differs from the input")
            result[key] = expected
            continue
        with stream:
            result[key] = hashlib.file_digest(stream, "sha256").hexdigest()
    return result


def placement(run):
    config = settings(run)
    state = json.loads(read(step(run, "openroad-stamidpnr-3") / "state_out.json"))
    metrics = state["metrics"]
    log = read(step(run, "openroad-globalplacement") / "openroad-globalplacement.log").decode()
    initial = re.search(r"Placement target density:\s+([\d.]+)", log)
    least = re.search(r"Target density at minimum routing congestion:\s+([\d.]+)", log)
    layer_log = read(step(run, "openroad-globalrouting") / "openroad-globalrouting.log").decode()
    grid = read(step(run, "mimic-sramcheckpowergrid") / "mimic-sramcheckpowergrid.log").decode()
    return dict(request=config["PL_TARGET_DENSITY_PCT"], clock_ns=config["CLOCK_PERIOD"],
                initial=round(float(initial[1]) * 100, 2),
                least_congested=round(float(least[1]) * 100, 2) if least else None,
                placement_cells=metrics["design__instance__count__stdcell"],
                placement_um2=metrics["design__instance__area__stdcell"],
                macro_um2=metrics["design__instance__area__macros"],
                grid=metrics["design__power_grid_violation__count"],
                grid_connected={n: f"All shapes on net {n} are connected." in grid
                                for n in ("VPWR", "VGND")},
                layers=congestion(layer_log), before_repair_sha256=inputs(run, state))


def shared(runs):
    rows = [placement(run) for run in runs]
    requests = [row.pop("request") for row in rows]
    if sorted(requests) != [40, 47, 48]:
        raise ValueError("Need 40%, 47% and 48%")
    if not all(row == rows[0] for row in rows):
        raise ValueError("The three placements differ")
    return dict(scope="global_route_only", requests=sorted(requests), **rows[0])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", nargs=3, type=Path, help="The three runs/wokwi directories")
    print(json.dumps(shared(parser.parse_args().runs), indent=2))
