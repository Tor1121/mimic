"""Check coverage and combine the per-layout tables and independent pin results."""
import argparse
from collections import Counter, defaultdict
import csv
from pathlib import Path
import xml.etree.ElementTree as ET

from audit import annotate
from sweep import PROFILES, Packet, drift_points, representatives, thresholds

CORNERS = ("slow", "fast")
MODES = ("stock", "registered")


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def write(path, rows):
    with path.open("w") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def coverage(rows, layout):
    """Require one verdict at every grid point, with no overlapping ranges."""
    groups = defaultdict(list)
    for r in rows:
        assert r["layout"] == layout
        key = r["corner"], r["kind"], int(r["ppm"]), r["mode"], int(r["skew_ps"])
        groups[key].append((int(r["lo_ps"]), int(r["hi_ps"]), r["result"]))
    remaining = set(groups)
    for kind, ppm in PROFILES:
        if kind == "eth48" and layout != "A":
            continue
        p = Packet(kind, ppm)
        for corner in CORNERS:
            for mode in (MODES if p.usb else ("stock",)):
                counts = defaultdict(Counter)
                for skew in (range(-100, 101, 10) if p.usb else (0,)):
                    key = corner, kind, ppm, mode, skew
                    remaining.remove(key)
                    start = -(p.period//60)*10
                    for lo, hi, result in groups[key]:
                        assert start == lo <= hi and hi % 10 == 0, (key, lo, hi)
                        assert result in ("P", "MP", "MMP", "MMM"), (key, result)
                        counts["boundary" if abs(skew) == 100 else "inside"][result] += (hi-lo)//10+1
                        start = hi+10
                    assert 6*(start-10) < p.period <= 6*start
                print(layout, corner, kind, ppm, mode, dict(counts))
    assert not remaining
    return groups


def check_run(folder, corner, name):
    cases = ET.parse(folder/"results.xml").findall(".//testcase")
    assert len(cases) == 1 and cases[0].get("name") == name
    assert not list(cases[0]) and float(cases[0].get("sim_time_ns")) > 0
    print(folder, annotate(folder, corner))


def boundaries(folder, cuts):
    for r in read(folder/"capture.csv"):
        pin = int(r["pin"]) * (1 if r["edge"] == "rise" else -1)
        delta = 3*int(r["offset_ps"]) - cuts[pin, int(r["level"])]
        if delta in (0, 30):
            yield dict(**r, capture="next" if delta else "same")


def compare_pins(root, layout, corner, cuts, groups):
    expected = set()
    for kind, ppm in PROFILES:
        if ppm or (kind == "eth48" and layout != "A"):
            continue
        p = Packet(kind)
        points = representatives(p, cuts)
        modes = MODES + ("bypass4", "bypass8", "bypass12") if p.usb else ("stock",)
        for mode in modes:
            expected.update((kind, 0, mode, phase, skew) for phase, skew in points)
            if p.retry and mode in MODES:
                for drift, phase, skew in drift_points(root/(layout+".csv"), corner, kind, mode):
                    expected.add((kind, drift, mode, phase, skew))
    for r in read(root/f"{layout}-{corner}-direct"/"pins.csv"):
        kind, ppm, mode = r["kind"], int(r["ppm"]), r["mode"]
        phase, skew = int(r["phase_ps"]), int(r["skew_ps"])
        expected.remove((kind, ppm, mode, phase, skew))
        prediction = ""
        if mode in MODES:
            spans = groups[corner, kind, ppm, mode, skew]
            prediction, = [v for lo, hi, v in spans if lo <= phase <= hi]
        yield dict(layout=layout, corner=corner, **r, replay=prediction)
    assert not expected, expected


def report(root, out, run):
    out.mkdir(exist_ok=True, parents=True)
    ranges, captures, pins = [], [], []
    for layout in ("main", "A"):
        rows = read(root/(layout+".csv"))
        groups = coverage(rows, layout)
        ranges.extend(rows)
        for corner in CORNERS:
            folder = root/f"{layout}-{corner}"
            check_run(folder, corner, "capture")
            check_run(root/(folder.name+"-direct"), corner, "transactions")
            cuts = thresholds(folder)
            captures.extend(dict(layout=layout, corner=corner, **r) for r in boundaries(folder, cuts))
            pins.extend(compare_pins(root, layout, corner, cuts, groups))
    assert len(captures) == 80
    write(out/f"receive-phase-{run}.csv", ranges)
    write(out/f"receive-edges-{run}.csv", captures)
    write(out/f"receive-pins-{run}.csv", pins)
    mismatches = [r for r in pins if r["replay"] and r["replay"] != r["result"]]
    print(len(pins), "pin tests including", sum(not r["replay"] for r in pins), "bypass trials")
    assert not mismatches, mismatches


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("run", type=int)
    args = parser.parse_args()
    report(args.root, args.out, args.run)
