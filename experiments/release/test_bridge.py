# SPDX-License-Identifier: Apache-2.0
"""The guide pass with Metal1: what it draws around the memory is one connected
path, joins every wire that left the memory, and stays outside it.

    python3 test_bridge.py PATH/TO/obstacle.py
"""
import importlib.util
import sys

spec = importlib.util.spec_from_file_location("obstacle", sys.argv[1])
o = importlib.util.module_from_spec(spec)
spec.loader.exec_module(o)
P, RIGHT, TOP = 10, 100, 200
G = o.Guide


def cells(g):
    return {(l, x, y) for l in range(g.low, g.high + 1)
            for x in range(g.x, g.X, P) for y in range(g.y, g.Y, P)}


def components(guides):
    """Boxes join where they share a grid cell on a layer."""
    groups = []
    for g in guides:
        mine = cells(g)
        rest = []
        for other in groups:
            if mine & other:
                mine |= other
            else:
                rest.append(other)
        groups = rest + [mine]
    return groups


def check(sides, index):
    up = [G(2, 2, 50, 100, 60, 250), G(4, 4, 20, 100, 30, 230)]
    out = o.bridge(up + sides, RIGHT, TOP, P, index)
    groups = components(out)
    assert len(groups) == 1, (len(groups), sides, index)
    for g in up:
        assert (g.low, g.x, g.Y - P) in groups[0]
    for g in sides:
        assert (g.low, g.X - P, g.y) in groups[0]
    assert all(g.x >= RIGHT or g.y >= TOP for g in out)
    assert all(g.low >= 1 and g.high <= 4 for g in out)


one, three = G(1, 1, 60, 50, 300, 60), G(3, 3, 60, 90, 150, 100)
for i in range(160):
    for sides in ([one], [three], [one, three], [one, G(1, 1, 70, 120, 130, 130)]):
        check(sides, i)
for bad in (G(1, 1, 60, 50, 300, 80), G(0, 0, 60, 50, 300, 60), G(1, 3, 60, 50, 300, 60)):
    try:
        check([bad], 0)
    except ValueError:
        continue
    raise SystemExit(f"accepted {bad}")
print("bridge: 640 cases connected and outside the memory, 3 wrong wires refused")
