# SPDX-License-Identifier: Apache-2.0
"""Read each route's own timing and voltage data, with native IR steps on dev4."""
from argparse import ArgumentParser
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys

from dev4 import VERSION, load, require
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "design2"))
import measure


def measurements(run, ir_run=None, placement_run=None):
    config = measure.settings(run)
    version = config.get("meta", {}).get("librelane_version")
    if version != VERSION:
        require(version in ("3.1.0rc1", None), "Unsupported layout version")
        return measure.measurements(run, ir_run, placement_run)
    require(ir_run is None, "Dev4 needs IR in the original run")
    require(not list(run.glob("*-mimic-openroad-irdropreport")), "Unexpected check-only IR step")
    if placement_run is not None:
        other = measure.settings(placement_run)
        require(other["meta"]["librelane_version"] == VERSION, "Mixed placement tools")
        for key in ("DESIGN_NAME", "PL_TARGET_DENSITY_PCT", "CLOCK_PERIOD"):
            require(other[key] == config[key], f"Different placement {key}")
    place = measure.step(placement_run or run, "openroad-globalplacement")
    log = measure.read(place / "openroad-globalplacement.log").decode()
    initial = re.search(r"Placement target density:\s+([\d.]+)", log)
    best = re.search(r"Target density at minimum routing congestion:\s+([\d.]+)", log)
    require(initial is not None, "No initial placement density")
    row = dict(request=config["PL_TARGET_DENSITY_PCT"], initial=round(float(initial[1])*100, 2),
               least_congested=round(float(best[1])*100, 2) if best else None)

    timed = load(measure.step(run, "openroad-stapostpnr") / "state_out.json")
    ir = measure.step(run, "openroad-irdropreport")
    require(load(ir / "state_in.json") == timed, "IR inputs differ from STA outputs")
    power = load(ir / "state_out.json")["metrics"]
    for name, field in measure.KEYS.items():
        value = timed["metrics"][field]
        require(math.isfinite(value) and value == power[field], "Changed or missing " + field)
        row[name] = value
    text = (ir / "irdrop.rpt").read_text()
    for net in ("VPWR", "VGND"):
        key = f"design_powergrid__drop__worst__net:{net}__corner:{measure.TYP}"
        # Check the printed values too. Older releases may only publish
        # aggregate metrics. Never use the aggregate for the other rail.
        sections = re.split(r"(?m)^Net\s*:\s*", text)[1:]
        section, = [s for s in sections if s.split()[0] == net]
        require(re.search(r"(?m)^Corner\s*:\s*" + measure.TYP + r"\s*$", section),
                "Wrong IR corner")
        printed, = re.findall(r"(?m)^Worstcase IR drop\s*:\s*([0-9.eE+\-]+)\s*V\s*$", section)
        drop = power.get(key, float(printed))
        require(math.isfinite(drop) and drop >= 0 and
                math.isclose(float(printed), drop, rel_tol=0.0051), "Wrong drop for " + net)
        row[net+"_mV"] = round(1000 * drop, 6)
        row[net+"_connected"] = f"All shapes on net {net} are connected." in text
    for key, suffix in (("nl", "nl.v"), ("def", "def")):
        views = list((run / "final" / key).glob("*." + suffix))
        if views:
            view, = views
            row[key + "_sha256"] = sha256(view.read_bytes()).hexdigest()
    final = run / "final/metrics.json"
    if final.is_file():
        values = load(final)
        for k in ("design__lvs_error__count", "magic__drc_error__count", "magic__illegal_overlap__count"):
            row[k] = values[k]
    return row


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    p.add_argument("--placement-run", type=Path)
    args = p.parse_args()
    print(json.dumps(measurements(args.run, placement_run=args.placement_run), indent=2, allow_nan=False))
