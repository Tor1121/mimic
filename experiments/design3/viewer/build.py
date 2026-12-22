# SPDX-License-Identifier: Apache-2.0
"""Verify the evidence and embed it in a standalone offline logic viewer."""
import argparse
import json
from pathlib import Path
import re
from decode import decode, simultaneous

HERE = Path(__file__).resolve().parent


def grants(path):
    first, second, *rest = path.read_text().splitlines()
    trace = {}
    for kind, line, order in [("priority", first, [0, 1]), ("fair", second, [0, 1, 2, 3])]:
        header, data = line.split(" releases ")
        nbits, period, start = re.fullmatch(kind + r" registers (\d+) period (\d+) first (\d+)", header).groups()
        series = [[int(i) for i in token.split("@")] for token in data.split()]
        assert int(period) == 99*len(order) and int(start) == 2 and int(nbits) > 3000
        assert series == [[order[i % len(order)], 99*(i+1)] for i in range(12)]
        trace[kind] = dict(bits=int(nbits), period=int(period), series=series)
    for key, n in [("fresh", 4), ("queued", 5)]:
        series = []
        for _ in range(n):
            step, t, machine = rest.pop(0).split()
            assert step == "finished"
            series.append([int(machine), int(t)])
        assert series == [[i % 4, 100+99*i] for i in range(n)]
        assert rest.pop(0) == f"last grant {series[-2][1]} release {series[-1][1]}"
        trace[key] = series
    assert not rest
    return trace


def build(path, second):
    data = json.loads(path.read_bytes())
    packets = decode(data)
    three = json.loads(second.read_bytes())
    simultaneous(three)
    assert [r["frame"] for r in data["polls"]] == [2047, 0, 1]
    assert [r["duplicate"] for r in data["polls"]] == [False, True, False]
    pages = grants(HERE.parent / "fair/evidence/c2-cycles.txt")
    source = (HERE / "viewer.html.in").read_text()
    for token, obj in (("TRACE", data), ("PACKETS", packets), ("PAGES", pages), ("TRIPLE", three)):
        key = "@@" + token + "@@"
        assert source.count(key) == 1
        source = source.replace(key, json.dumps(obj, separators=(",", ":")).replace("<", r"\u003c"))
    return source


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Keep assertions enabled")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("trace", type=Path)
    p.add_argument("three", type=Path)
    p.add_argument("html", type=Path)
    a = p.parse_args()
    out = build(a.trace, a.three)
    a.html.write_text(out)
