# SPDX-License-Identifier: Apache-2.0
"""Record extracted timing even on a failed route. No signoff decision here."""
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys

from physical import clock_rule, corners, digest, load, require, source
from hold_paths import scan


def sample(paths, corner, mode, slack):
    """Count below-margin endpoints in the printed subset, using both path groups."""
    values, groups = scan(paths, corner, mode, slack)
    limit = .50 if mode == "max" else .15
    row = dict(groups=groups, sha256=sha256(paths).hexdigest(), printed=len(values),
               negative=sum(v < 0 for v, _ in values.values()),
               below_floor=sum(v < limit for v, _ in values.values()))
    if mode == "min":
        row["below_preferred"] = sum(v < .30 for v, _ in values.values())
    row["worst_pin"] = min(values, key=values.get)
    return row


def inputs(run, stage):
    rcx, = run.glob("*-openroad-rcx")
    require((stage / "state_in.json").read_bytes() == (rcx / "state_out.json").read_bytes(),
            "Extraction and timing states differ")
    before = load(stage / "state_in.json")
    after = load(stage / "state_out.json")
    hashes = {}
    for key in ("nl", "pnl", "def", "odb", "sdc", "spef"):
        require(before[key] == after[key], "Timing input changed at " + key)
        path = before[key]
        if key == "spef":
            require(set(path) == {"nom_*"}, "Unexpected extraction corners")
            path = path["nom_*"]
            require(Path(path).is_relative_to(rcx), "Different extraction")
        require(Path(path).resolve().is_relative_to(run), "Timing input outside this route")
        hashes[key] = digest(Path(path))
    return hashes


def skew_terms(text, value):
    terms = []
    for term in ("source latency", "target latency", "clock uncertainty", "CRPR"):
        number, = re.findall(r"^ *([-+.0-9]+) " + term + r"(?: |$)", text, re.M)
        terms.append(float(number))
    require(abs(sum(terms) - value) <= .0000021, "Skew components do not add up")


def inspect(folder, timed):
    corner = folder.name
    row = {k: timed[f"{field}__corner:{corner}"] for k, field in corners.COUNTERS.items()}
    log = (folder / "sta.log").read_text().splitlines()
    logged = {}
    for name, mode in (("setup", "max"), ("hold", "min")):
        slack = timed[f"timing__{name}__ws__corner:{corner}"]
        ws = folder / f"ws.{mode}.rpt"
        label, number = ws.read_text().strip().splitlines()[-1].split(": ")
        require(label == corner and math.isfinite(slack) and float(number) == slack,
                f"Different {corner} {name} slack")
        row[name + "_ns"] = slack
        row[name + "_paths"] = sample((folder / f"{mode}.rpt").read_bytes(), corner, mode, slack)
        row[name + "_paths"]["ws_sha256"] = digest(ws)
        key = f"clock__skew__worst_{name}__corner:{corner}"
        logged[key], = [float(s.split()[2]) for s in log if s.startswith("%OL_METRIC_F " + key + " ")]
        skew_terms((folder / f"skew.{mode}.rpt").read_text(), logged[key])
    # Compare the step with the independently written STA log and reports.
    # Only the full physical review can compare these with a final snapshot.
    row["skew"] = clock_rule.skew(folder, corner, timed, logged)
    return row


def record(work):
    run = work / "chip/runs/wokwi"
    stage, = run.glob("*-openroad-stapostpnr")
    drt, = run.glob("*-openroad-detailedrouting")
    detail = load(drt / "state_out.json")["metrics"]
    timed = load(stage / "state_out.json")["metrics"]
    trace = {int(k.split(":")[-1]): v for k, v in detail.items()
             if k.startswith("route__drc_errors__iter:")}
    iterations = [trace[i] for i in range(len(trace))]
    require(iterations and iterations[-1] == detail["route__drc_errors"], "Missing final iteration")
    routing = dict(violations=iterations, wire_um=detail["route__wirelength"], vias=detail["route__vias"],
                   elapsed=(drt / "runtime.txt").read_text().strip(), state_sha256=digest(drt / "state_out.json"))
    for key in ("antenna__violating__nets", "antenna__violating__pins", "design__disconnected_pin__count",
                "route__drc_errors"):
        routing[key] = timed[key]
    return dict(scope="After detailed routing and extraction. Diagnostic only. No signoff credit.",
                src=source(work), settings=clock_rule.settings(work),
                density=load(run / "resolved.json")["PL_TARGET_DENSITY_PCT"],
                inputs=inputs(run, stage), sta_sha256=digest(stage / "state_out.json"),
                routing=routing, corners={c: inspect(stage / c, timed) for c in corners.CORNERS})


if __name__ == "__main__":
    trial, = sys.argv[1:]
    print(json.dumps(record(Path(trial).resolve()), indent=2, allow_nan=False))
