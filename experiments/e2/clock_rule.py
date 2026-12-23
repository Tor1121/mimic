# SPDX-License-Identifier: Apache-2.0
"""Check clock settings and read path skew independently of clock latency spread."""
import hashlib
import json
import math
import re


BASE = "b2d1b85ec533b0f98b3cbce2aa5a21969736452005a5ea7c77267544ae2b2c21"
NDR, ITERS = "CTS_APPLY_NDR", "GRT_OVERFLOW_ITERS"


def need(condition, label):
    if not condition:
        raise ValueError(label)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inputs(meta):
    """Normalize only density to the original local pilot's byte hash."""
    path = meta / "before-clock.json"
    source = path.read_bytes()
    base = json.loads(source)
    d = base["PL_TARGET_DENSITY_PCT"]
    key = b'"PL_TARGET_DENSITY_PCT": '
    target = key + str(d).encode() + b","
    need(type(d) is int and 35 <= d <= 65 and source.count(target) == 1, "Unexpected density")
    normalized = source.replace(target, key + b"50,")
    need(hashlib.sha256(normalized).hexdigest() == BASE, "Changed original configuration")
    config = json.loads((meta / "config_merged.json").read_bytes())
    if config == {**base, NDR: "none"}:
        return {NDR: "none", ITERS: 50}
    need(config == {**base, ITERS: 5}, "Unexpected clock or routing change")
    return {NDR: "half", ITERS: 5}


def settings(work):
    meta = work / "evidence"
    run = work / "chip/runs/wokwi"
    policy = inputs(meta)
    resolved = json.loads((run / "resolved.json").read_bytes())
    need(all(resolved[key] == value for key, value in policy.items()), "Different clock settings")
    held = (meta / "selection.json").is_file()
    if held:
        parent = json.loads((meta / "placement/original.json").read_bytes())
        need(parent["clock_rule"] == policy, "Mixed clock settings in hold pass")
    for step, key in (("cts", NDR), ("globalrouting", ITERS)):
        configs = list(run.glob("*-openroad-" + step + "/config.json"))
        if not configs and held:
            continue  # This step, if skipped by the restart, comes from the checked parent.
        path, = configs
        need(json.loads(path.read_bytes())[key] == policy[key], "Different setting at " + step)
    return policy


def skew(folder, corner, timed, final):
    """Full precision metric, printed path and both step and final outputs must agree."""
    result = {}
    hashes = {}
    for check, mode in (("setup", "max"), ("hold", "min")):
        name = f"clock__skew__worst_{check}__corner:{corner}"
        path = folder / f"skew.{mode}.rpt"
        hashes[path.name] = sha(path)
        report = path.read_text()
        metric, = re.findall(r"^Writing metric " + re.escape(name) + r": (\S+)$", report, re.M)
        printed, = re.findall(r"^\s*(\S+) " + check + " skew$", report, re.M)
        value = float(metric)
        need(math.isfinite(value) and float(printed) == round(value, 6), "Different printed path skew")
        # Single-corner mid-route steps store only six significant digits.
        need(timed[name] == final[name] and timed[name] in (value, float(f"{value:.6g}")),
             "Different skew in " + corner)
        result[check + "_ns"] = value
    path = folder / "clock.rpt"
    hashes[path.name] = sha(path)
    text = path.read_text()
    directions = re.findall(r"^(rise|fall) -> (rise|fall)$", text, re.M)
    pairs = re.findall(r"^ *([0-9.-]+) +([0-9.-]+) latency\n +([0-9.-]+) skew$", text, re.M)
    need(len(directions) == 4 and len(set(directions)) == 4, "Missing clock edges")
    latencies = {}
    for edges, pair in zip(directions, pairs, strict=True):
        lo, hi, spread = map(float, pair)
        need(0 <= lo <= hi and spread >= 0 and abs(hi - lo - spread) < 1.51e-6, "Clock spread")
        latencies["-".join(edges)] = dict(min_ns=lo, max_ns=hi, spread_ns=spread)
    return dict(**result, latency=latencies, sha256=hashes)


def post_route(run, corners):
    sta, = run.glob("*-openroad-stapostpnr")
    timed = json.loads((sta / "state_out.json").read_bytes())["metrics"]
    final = json.loads((run / "final/metrics.json").read_bytes())
    return {corner: skew(sta / corner, corner, timed, final) for corner in corners}
