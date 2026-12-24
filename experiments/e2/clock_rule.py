# SPDX-License-Identifier: Apache-2.0
"""Check clock settings and read path skew independently of clock latency spread."""
import hashlib
import json
import math
import re
import struct


BASE = "b2d1b85ec533b0f98b3cbce2aa5a21969736452005a5ea7c77267544ae2b2c21"
RESOLVED = "f01be8d2eb121ef9bde6efcb2a632a1a8678697ffab30f826cceebd0b56e038f"
NDR, ITERS = "CTS_APPLY_NDR", "GRT_OVERFLOW_ITERS"
SIGNAL_M1 = dict(RT_MIN_LAYER="Metal1", RT_CLOCK_MIN_LAYER="Metal2")
STANDARD = dict(RT_MIN_LAYER="Metal2", RT_CLOCK_MIN_LAYER=None)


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
    if (meta / "signal-m1.json").exists():
        change = {NDR: "none", **SIGNAL_M1}
        need(json.loads((meta / "signal-m1.json").read_bytes()) == change and
             not set(base).intersection(change) and config == base | change, "Different signal layer policy")
        return {NDR: "none", ITERS: 50}
    if config == {**base, NDR: "none"}:
        return {NDR: "none", ITERS: 50}
    need(config == {**base, ITERS: 5}, "Unexpected clock or routing change")
    return {NDR: "half", ITERS: 5}


def unchanged(resolved, chip, pdk, *, signal_m1=False):
    """The 427 other fields of the original dev4 run, with local paths normalized."""
    need(resolved["DESIGN_DIR"] == str(chip / "src") and resolved["PDK_ROOT"] == pdk,
         "Different design or PDK directory")
    fixed = {k: v for k, v in resolved.items() if k not in (NDR, ITERS, "PL_TARGET_DENSITY_PCT")}
    if signal_m1:
        need(resolved[NDR] == "none" and resolved[ITERS] == 50 and
             all(k in fixed and fixed[k] == v for k, v in SIGNAL_M1.items()), "Wrong Metal1 trial")
        fixed.update(STANDARD)
    canonical = json.dumps(fixed, sort_keys=True, separators=(",", ":"))
    canonical = canonical.replace(str(chip), "<chip>").replace(pdk, "<pdk>")
    need(len(fixed) == 427 and hashlib.sha256(canonical.encode()).hexdigest() == RESOLVED,
         "Another resolved setting changed")


def settings(work):
    meta = work / "evidence"
    run = work / "chip/runs/wokwi"
    policy = inputs(meta)
    resolved = json.loads((run / "resolved.json").read_bytes())
    need(all(resolved[key] == value for key, value in policy.items()), "Different clock settings")
    held = (meta / "selection.json").is_file()
    signal_m1 = (meta / "signal-m1.json").is_file()
    if signal_m1:
        need(all(resolved[k] == v for k, v in SIGNAL_M1.items()), "Wrong effective layers")
    if held:
        parent = json.loads((meta / "placement/original.json").read_bytes())
        need(parent["clock_rule"] == policy, "Mixed clock settings in hold pass")
        need(parent.get("signal_layers", STANDARD) == (SIGNAL_M1 if signal_m1 else STANDARD),
             "Mixed layer settings in hold pass")
    else:
        unchanged(resolved, work / "chip", json.loads((meta / "kit.json").read_bytes())["root"],
                  signal_m1=signal_m1)
    for step, key in (("cts", NDR), ("globalrouting", ITERS)):
        configs = list(run.glob("*-openroad-" + step + "/config.json"))
        if not configs and held:
            continue  # This step, if skipped by the restart, comes from the checked parent.
        path, = configs
        config = json.loads(path.read_bytes())
        need(config[key] == policy[key], "Different setting at " + step)
        if signal_m1 and step == "globalrouting":
            need(all(config[k] == v for k, v in SIGNAL_M1.items()), "Different global routing range")
    return policy


def skew(folder, corner, timed, final=None):
    """Full precision metric, printed path and both step and final outputs must agree."""
    result = {}
    hashes = {}
    if final is not None:
        # Multi-corner OpenSTA writes unrounded metrics to the per-corner log.
        log = folder / "sta.log"
        hashes[log.name] = sha(log)
        metrics = [line for line in log.read_text().splitlines() if line.startswith("%OL_METRIC_F ")]
    for check, mode in (("setup", "max"), ("hold", "min")):
        name = f"clock__skew__worst_{check}__corner:{corner}"
        path = folder / f"skew.{mode}.rpt"
        hashes[path.name] = sha(path)
        report = path.read_text()
        printed, = re.findall(r"^\s*(\S+) " + check + " skew$", report, re.M)
        if final is not None:
            metric, = [line.split()[2] for line in metrics if line.split()[1] == name]
            value = float(metric)
            need(timed[name] == final[name] == value, "Different skew in " + corner)
        else:
            # Single-corner mid-route steps store only six significant digits.
            metric, = re.findall(r"^Writing metric " + re.escape(name) + r": (\S+)$", report, re.M)
            value = float(metric)
            need(timed[name] == float(f"{value:.6g}"), "Different mid-route skew")
        # Path text renders the single-precision value to six decimal places.
        path_ns, = struct.unpack("f", struct.pack("f", value))
        need(math.isfinite(value) and printed == f"{path_ns:.6f}", "Different printed path skew")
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


def global_route(work):
    """Congestion at the end of global routing, before guide and timing repair."""
    policy = settings(work)
    meta = work / "evidence"
    if (meta / "selection.json").exists():
        record = json.loads((meta / "placement/original.json").read_bytes())["initial_global_route"]
        need(record["settings"] == policy, "Hold pass changed its parent routing policy")
        return record
    step, = (work / "chip/runs/wokwi").glob("*-openroad-globalrouting")
    return read_global(step, policy)


def read_global(step, policy):
    need((step / "state_out.json").is_file(), "Unfinished global routing")
    log = step / "openroad-globalrouting.log"
    raw = log.read_text()
    _, report = raw.split("[INFO GRT-0096] Final congestion report:")
    rows = re.findall(r"^(Metal\d+|Total)\s+(\d+)\s+(\d+)\s+[\d.]+%\s+"
                      r"\d+ / +\d+ / +(\d+)\s*$", report, re.M)
    need([r[0] for r in rows] == ["Metal1", "Metal2", "Metal3", "Metal4", "Total"],
         "Incomplete layer report")
    for i in range(1, 4):
        need(sum(int(r[i]) for r in rows[:-1]) == int(rows[-1][i]), "Congestion totals")
    nets, = re.findall(r"GRT-0014\] Routed nets: (\d+)", report)
    length, = re.findall(r"GRT-0018\] Total wirelength: (\d+) um", report)
    duration = (step / "runtime.txt").read_text().strip()
    need(re.fullmatch(r"\d+:\d\d:\d\d\.\d+", duration), "Missing global route runtime")
    return dict(settings=policy, log_sha256=sha(log), elapsed=duration, nets=int(nets),
                wire_um=int(length), ndr_drops=raw.count("GRT-0273"),
                overflow_by_layer={name: int(n) for name, _, _, n in rows[:-1]},
                overflow=int(rows[-1][3]))


if __name__ == "__main__":
    from pathlib import Path
    import sys

    records = [global_route(Path(d).resolve()) for d in sys.argv[1:]]
    need(records and all(r["settings"] == records[0]["settings"] for r in records),
         "Supply only routes with identical clock and iteration settings")
    print(json.dumps(records, indent=2))
