# SPDX-License-Identifier: Apache-2.0
"""Compare the saved pilot CTS and its size-seven replay before hold repair."""
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys

from verif.layout.electrical import failures


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def measure(run):
    cts, = run.glob("*-openroad-cts")
    sta, = run.glob("*-openroad-stamidpnr-1")
    if (cts / "state_out.json").read_bytes() != (sta / "state_in.json").read_bytes():
        raise ValueError("The estimate must use the CTS result directly")
    cfg = read(run / "resolved.json")
    metrics = read(sta / "state_out.json")["metrics"]
    corner = "nom_typ_1p20V_25C"
    checks = (sta / "checks.rpt").read_text()
    if corner + " Corner" not in checks:
        raise ValueError("Wrong estimate corner")
    log = cts / "openroad-cts.log"
    count, area = re.findall(r"^  Total\s+(\d+)\s+([\d.]+)\s*$", log.read_text(), re.M)[-1]
    if int(count) != metrics["design__instance__count__stdcell"] + 1 or metrics["design__instance__count__macros"] != 1:
        raise ValueError("Unexpected instance count")
    print("dev4", cfg["CTS_APPLY_NDR"], cfg["GRT_OVERFLOW_ITERS"],
          "cluster", cfg["CTS_SINK_CLUSTERING_SIZE"], corner)
    print("CTS log", digest(log), "checks", digest(sta / "checks.rpt"))
    print("Total instances including the SRAM", count, "area um^2", area)
    for kind in ("stdcell", "class:clock_buffer", "class:clock_inverter"):
        print(kind, metrics["design__instance__count__" + kind], metrics["design__instance__area__" + kind])
    # One driver per clock, including the clock input port. Count all
    # other terminals, including dummy loads, irrespective of net names.
    placement = Path(read(cts / "state_out.json")["def"])
    nets = placement.read_text().split("\nNETS ")[1].split("END NETS")[0]
    loads = [len(re.findall(r"\( [^()]*? \)", body)) - 1
             for body in re.findall(r"^    - \S+ ([^;]*?)\+ USE CLOCK\b", nets, re.M)]
    if len(loads) != nets.count("+ USE CLOCK") or min(loads) < 1:
        raise ValueError("Incomplete clock net list")
    print("DEF", digest(placement), "clock nets", len(loads), "maximum fanout", max(loads))
    for kind in ("fanout", "slew", "cap"):
        n = sum(k == kind for k, *_ in failures(checks))
        if n != metrics[f"design__max_{kind}_violation__count__corner:{corner}"]:
            raise ValueError(kind)
        if kind == "fanout" and n != sum(value > 8 for value in loads):
            raise ValueError("DEF and reported fanout violations differ")
        print(kind, "violations", n)
    for kind, mode in (("setup", "max"), ("hold", "min")):
        slack = float((sta / f"ws.{mode}.rpt").read_text().strip().split(": ")[-1])
        if not math.isclose(slack, metrics[f"timing__{kind}__ws__corner:{corner}"], rel_tol=1e-5):
            raise ValueError(kind)
        print(kind, "estimated slack ns", round(slack, 6), "violations",
              metrics[f"timing__{kind}_vio__count__corner:{corner}"])


if __name__ == "__main__":
    pilot, replay = map(Path, sys.argv[1:])
    before = read(pilot / "resolved.json")
    if (before["meta"]["librelane_version"] != "3.1.0.dev4" or
            before["CTS_SINK_CLUSTERING_SIZE"] is not None or
            read(replay / "resolved.json") != dict(before, CTS_SINK_CLUSTERING_SIZE=7)):
        raise ValueError("Expected only the cluster size to change")
    state, = pilot.glob("*-openroad-detailedplacement/state_out.json")
    print("Placement state", digest(state), "ODB", digest(Path(read(state)["odb"])))
    for run in (pilot, replay):
        initial, = run.glob("*-openroad-cts/state_in.json")
        if initial.read_bytes() != state.read_bytes():
            raise ValueError("Placement changed")
        measure(run)
