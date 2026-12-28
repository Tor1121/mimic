"""Validate a complete USB log before calculating per-message costs."""

import argparse
import re
from fractions import Fraction as Q
from pathlib import Path

JOBS = ["uart", "spi", "record", "capacity", "eth", "memory", "ping", "can", "ls", "fs"]
# Microseconds. CAN sample at 75% of the ACK slot, measured from CRC end.
LIMITS = {
    "memory": (0, Q(345, 100)),
    "ping": (Q(96, 10), None),
    "can": (2, Q(7, 2)),
    "ls": (Q(4, 3), Q(13, 3)),
    "fs": (Q(1, 6), Q(5, 8)),
}
WINDOW = dict(zip(JOBS, [11000, 11000, 1032, None, 830, 710, 140, 320, 140, 32]))
KEYS = [
    "n",
    "units",
    "loops",
    "arm",
    "idle",
    "dma",
    "total",
    "irq",
    "handler",
    "busy_min",
    "busy_max",
    "min",
    "mid_lo",
    "mid_hi",
    "max",
    "late",
    "errors",
]
CASES = [(j, mhz, load) for mhz in (48, 125) for j in JOBS for load in range(2 if j in LIMITS else 1)]


def check(condition, message):
    if not condition:
        raise ValueError(message)


def validate(job, mhz, load, d):
    timed = job in LIMITS
    n = d["n"]
    check(n == (10000 if timed else 4), "wrong trial count")
    units = d["units"]
    if job == "capacity":
        check(1024 < units <= 264 * 512 and not units % 2, "bad capacity")
    else:
        check(units == (1 if timed else 1000), "wrong units")
    loops = (WINDOW[job] or units + 32) * mhz // 4
    check(d["loops"] == loops, "wrong idle iterations")
    check(4 * loops * n <= d["idle"] <= (4 * loops + 64) * n, "idle calibration")
    check(0 < d["arm"] < n * 0x1000000, "arm clocks")
    for key in ("total", "dma"):
        check(4 * loops * n <= d[key] < 0xF00000 * n, "elapsed clocks")
    usb = job in ("ls", "fs")
    check(d["irq"] == (2 * n if usb else 0), "incorrect interrupt count")
    check((0 < d["handler"] < 4 * loops) if usb else d["handler"] == 0, "handler clocks")
    check(
        (96 <= d["busy_min"] <= d["busy_max"] < 4 * loops)
        if load
        else d["busy_min"] == d["busy_max"] == 0,
        "interrupt load",
    )
    delay = [d[k] for k in ("min", "mid_lo", "mid_hi", "max")]
    check(delay == sorted(delay), "inconsistent percentiles")
    if timed:
        check(all(t % 2 and 0 < t < min(65536, 4 * loops) for t in delay), "timer")
        lo, hi = LIMITS[job]
        early = [t < lo * mhz for t in delay]
        late = [hi is not None and t > hi * mhz for t in delay]
        # A rank below/above the window forces all smaller/larger ranks out.
        ranks = (1, n // 2, n // 2 + 1, n)
        least = max([r for r, flag in zip(ranks, early) if flag] + [0])
        least += max([n - r + 1 for r, flag in zip(ranks, late) if flag] + [0])
        good = [r for r, a, b in zip(ranks, early, late) if not a and not b]
        most = n - (good[-1] - good[0] + 1 if good else 0)
        check(least <= d["late"] <= most, "miss count disagrees with timer")
    else:
        check(not any(delay) and not d["late"], "unexpected timing")
    check(d["errors"] == 0, "wire or instrumentation failure")


def parse(text):
    lines = text.splitlines()
    check(len(lines) == len(CASES) + 2 and lines[0] == "PICO-DMA 1", "missing or extra lines")
    rows = {}
    for key, line in zip(CASES, lines[1:-1]):
        job, mhz, load = key
        parts = line.split()
        check(
            len(parts) == len(KEYS) + 5 and parts[:4] == ["CASE", job, str(mhz), str(load)],
            f"expected {key}",
        )
        d = {}
        for field, token in zip(KEYS, parts[4:-1]):
            check(re.fullmatch(field + r"=(0|[1-9][0-9]{0,15})", token), f"{key} bad {field}")
            d[field] = int(token.split("=")[1])
        validate(*key, d)
        check(parts[-1] == ("FAIL" if d["late"] else "PASS"), "case verdict")
        rows[key] = d
    check(rows["capacity", 48, 0]["units"] == rows["capacity", 125, 0]["units"], "changed capacity")
    failed = any(d["late"] for d in rows.values())
    check(lines[-1] == "END PICO-DMA " + ("FAIL" if failed else "PASS"), "final verdict")
    return rows


def costs(d):
    n = d["n"]
    return tuple(
        Q(x, n) for x in (d["irq"], d["total"] - d["idle"], d["dma"] - d["idle"], d["total"] - d["dma"])
    )


def times(d, mhz):
    return Q(d["min"], mhz), Q(d["mid_lo"] + d["mid_hi"], 2 * mhz), Q(d["max"], mhz)


def main(args=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    args = parser.parse_args(args)
    try:
        rows = parse(args.log.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(
        "job MHz load units arm/msg IRQ/msg gross control net handler_max busy_min..max min/median/max_us missed"
    )
    for (job, mhz, load), d in rows.items():
        timing = "/".join(f"{float(v):.6f}" for v in times(d, mhz)) if job in LIMITS else "-"
        print(
            job,
            mhz,
            load,
            d["units"],
            f"{d['arm'] / d['n']:.2f}",
            *(f"{float(x):.4f}" for x in costs(d)),
            d["handler"],
            f"{d['busy_min']}..{d['busy_max']}",
            timing,
            d["late"],
        )
    return int(any(d["late"] for d in rows.values()))


if __name__ == "__main__":
    raise SystemExit(main())
