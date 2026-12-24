# SPDX-License-Identifier: Apache-2.0
"""Compare only the first global route, before the detailed routing probe."""
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "design2"))
from congestion import congestion
from measure import step


def report(chip):
    run = chip / "runs/wokwi"
    config = json.loads((run / "resolved.json").read_bytes())
    sys.path.insert(0, str(chip / "experiments/two_crc/dev4"))
    from verify import configuration
    configuration(config)
    if (config["CLOCK_PERIOD"], config["OPENROAD_THREADS"]) != (20.833333, 2):
        raise ValueError("Wrong period or thread count")
    clock = json.loads((step(run, "openroad-cts") / "config.json").read_bytes())
    if (clock["CTS_APPLY_NDR"], config["CTS_APPLY_NDR"], config["GRT_OVERFLOW_ITERS"]) != ("none", "none", 50):
        raise ValueError("Different clock spacing or iteration budget")
    route = step(run, "openroad-globalrouting")
    log = (route / "openroad-globalrouting.log").read_bytes()
    metrics = json.loads((route / "state_out.json").read_bytes())["metrics"]
    synth = json.loads((step(run, "yosys-synthesis") / "state_out.json").read_bytes())["metrics"]
    place = (step(run, "openroad-globalplacement") / "openroad-globalplacement.log").read_text()
    density = re.search(r"Placement target density:\s+([\d.]+)", place)
    grid = (step(run, "mimic-checkpowergrid") / "mimic-checkpowergrid.log").read_text()
    if not all(f"All shapes on net {n} are connected." in grid for n in ("VPWR", "VGND")):
        raise ValueError("Missing power grid connectivity")
    return dict(CTS_APPLY_NDR=config["CTS_APPLY_NDR"],
                GRT_OVERFLOW_ITERS=config["GRT_OVERFLOW_ITERS"],
                synthesis_cells=synth["design__instance__count"],
                synthesis_um2=synth["design__instance__area"],
                initial_pct=round(float(density[1]) * 100, 2),
                cells=metrics["design__instance__count__stdcell"],
                area_um2=metrics["design__instance__area__stdcell"],
                grid=metrics["design__power_grid_violation__count"],
                layers=congestion(log.decode()),
                log_sha256=hashlib.sha256(log).hexdigest(),
                sources_sha256=hashlib.sha256((chip / "source.sha256").read_bytes()).hexdigest())


if __name__ == "__main__":
    print(json.dumps(report(Path(sys.argv[1])), indent=2))
