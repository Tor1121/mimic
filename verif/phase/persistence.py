"""Extend every exhausted USB transaction beyond the normal retry budget."""
from array import array
from collections import Counter, defaultdict
import csv
import ctypes
from pathlib import Path
import sys

from sweep import Packet, events, intervals, samples, thresholds, trial

ATTEMPTS = 12


def test(root, layout):
    rtl = ctypes.CDLL(str((root/layout/"chip.so").resolve()))
    failed = defaultdict(list)
    with (root/(layout+".csv")).open() as stream:
        for r in csv.DictReader(stream):
            if r["result"] == "MMM":
                assert r["kind"] in ("ls", "fs") and r["mode"] == "stock"
                key = r["corner"], r["kind"], int(r["ppm"]), int(r["skew_ps"])
                failed[key].append((int(r["lo_ps"]), int(r["hi_ps"])))
    counts = Counter()
    for corner in ("slow", "fast"):
        cuts = thresholds(root/f"{layout}-{corner}")
        cache = {}
        for (c, kind, ppm, skew), spans in failed.items():
            if c != corner:
                continue
            p = Packet(kind, ppm)
            wave = events(p, cuts, skew)
            total = 0
            for lo, hi in intervals(p, wave, ATTEMPTS):
                if not any(a <= lo <= b for a, b in spans):
                    continue
                key = samples(p, wave, lo, ATTEMPTS)
                assert key == samples(p, wave, hi, ATTEMPTS)
                # Pin order and polarities are fixed for a given packet.
                clocks = array("H", (t for changes, _, _ in key for t, _, _ in changes))
                signature = kind, ppm, clocks.tobytes()
                if signature not in cache:
                    cache[signature] = trial(rtl, p, key)
                result = cache[signature]
                if result != "M"*ATTEMPTS:
                    print("late response", layout, corner, kind, ppm, skew, lo, hi, result, flush=True)
                total += (hi-lo)//10+1
                counts[result] += (hi-lo)//10+1
            assert total == sum((b-a)//10+1 for a, b in spans)
        print(layout, corner, len(cache), "distinct sequences", flush=True)
    print(layout, dict(counts))
    assert set(counts) <= {"M"*ATTEMPTS}


if __name__ == "__main__":
    test(Path(sys.argv[1]), sys.argv[2])
