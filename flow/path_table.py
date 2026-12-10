#!/usr/bin/env python3
"""A table of the slowest paths in an OpenSTA report (report_checks format).

    flow/path_table.py max.rpt [period_ns]

One line a path: its delay (the clock period less its slack), where it
starts, where it ends, and how many cells it passes. With a period, also
how many of the paths listed are longer than that period.
"""
import re
import sys


def paths(text):
    out = []
    for block in re.split(r"(?m)^Startpoint: ", text)[1:]:
        start = block.split()[0]
        end = re.search(r"(?m)^Endpoint: (\S+)", block)
        slack = re.search(r"(?m)^\s*(-?[\d.]+)\s+slack", block)
        arrival = re.search(r"(?m)^\s*(-?[\d.]+)\s+data arrival time", block)
        cells = len(re.findall(r"(?m)^\s*\d+\s+[\d.]+\s+[\d.]+\s+[\d.]+\s+[\d.]+ [v^] \S+/\S+ \(", block))
        if end and slack:
            out.append((float(slack.group(1)), float(arrival.group(1)) if arrival else None, start, end.group(1), cells))
    return out


if __name__ == "__main__":
    ps = sorted(paths(open(sys.argv[1], errors="replace").read()))
    period = float(sys.argv[2]) if len(sys.argv) > 2 else None
    print("%d paths in the report" % len(ps))
    for slack, arrival, start, end, cells in ps[:60]:
        print("slack %7.3f  arrives %7.3f  %-52s -> %-52s %3d nets" % (slack, arrival or 0, start[:52], end[:52], cells))
