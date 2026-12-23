# SPDX-License-Identifier: Apache-2.0
"""Bind the clock rule to the outer post-route STA and final metrics."""
import json
import math

NDR = "CTS_APPLY_NDR"
ITERS = "GRT_OVERFLOW_ITERS"
CLUSTER = "CTS_SINK_CLUSTERING_SIZE"
CORNERS = ("nom_slow_1p08V_125C", "nom_typ_1p20V_25C", "nom_fast_1p32V_m40C")


def read(path):
    return json.loads(path.read_bytes())


def report(run, merged, ordinary=None):
    config = read(run/"resolved.json")
    settings = {NDR: config[NDR], ITERS: config[ITERS]}
    expected = {NDR: merged.get(NDR, "half"), ITERS: merged.get(ITERS, 50)}
    if settings != expected or config["PL_TARGET_DENSITY_PCT"] != merged["PL_TARGET_DENSITY_PCT"]:
        raise ValueError("Resolved clock settings or density differ from the staged build")
    if (settings[NDR], settings[ITERS]) not in {("none", 50), ("half", 5)}:
        if settings != {NDR: "half", ITERS: 50} or merged["PL_TARGET_DENSITY_PCT"] != 50:
            raise ValueError("Unexpected clock settings outside the pilot")
    if config.get(CLUSTER) is not None or CLUSTER in merged:
        if config.get(CLUSTER) != 7 or merged.get(CLUSTER) != 7:
            raise ValueError("Unexpected clock sink clustering size")
        settings[CLUSTER] = 7
    if ordinary is None:
        for step, key in (("cts", NDR), ("globalrouting", ITERS)):
            path, = run.glob(f"[0-9]*-openroad-{step}/config.json")
            if read(path)[key] != settings[key]:
                raise ValueError(f"{key} changed at {step}")
            if step == "cts" and read(path).get(CLUSTER) != settings.get(CLUSTER):
                raise ValueError("Clock sink clustering size changed at CTS")
    elif ordinary["clock_report"]["settings"] != settings:
        raise ValueError("Hold pass differs from the original CTS or global routing")

    # The aggregate skew can be the typical corner only. Keep both signs
    # at each corner, from this pass's own extracted timing.
    sta, = run.glob("[0-9]*-openroad-stapostpnr/state_out.json")
    timed = read(sta)["metrics"]
    final = read(run/"final/metrics.json")
    rows = {}
    for corner in CORNERS:
        row = {}
        for mode in ("setup", "hold"):
            for field, metric in ((mode, f"timing__{mode}__ws"),
                                  (mode+"_skew", f"clock__skew__worst_{mode}")):
                key = metric+"__corner:"+corner
                value = timed[key]
                if type(value) not in (float, int) or not math.isfinite(value) or final[key] != value:
                    raise ValueError(f"Invalid or inconsistent {key}")
                row[field+"_ns"] = value
        rows[corner] = row
    return dict(settings=settings, inherited=ordinary is not None, corners=rows)
