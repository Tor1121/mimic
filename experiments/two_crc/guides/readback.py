# SPDX-License-Identifier: Apache-2.0
"""Compare both serialized ODBs with an independent, per-layer guide graph."""
from collections import Counter
from pathlib import Path
import json
import sys

from reproduce import Design, Tech, box_coords, file_hash, inventory, terminals


def shapes(net):
    return Counter((g.getLayer().getRoutingLevel(), g.getViaLayer().getRoutingLevel(),
                    *box_coords(g.getBox()), g.isConnectedToTerm(), g.isJumper(), g.isCongested())
                   for g in net.getGuides())


def components(rows, xs, ys):
    """Flood each covered plane separately, crossing only at recorded vias."""
    nodes, vias = set(), {}
    # The final row next to the die edge can be taller than one pitch.
    for a, b, left, bottom, right, top, *_ in rows:
        x, y, X, Y = xs[left], ys[bottom], xs[right], ys[top]
        if a != b:
            assert b == a + 1 and X - x == Y - y == 1
            vias.setdefault((a, x, y), set()).add((b, x, y))
            vias.setdefault((b, x, y), set()).add((a, x, y))
        for layer in range(a, b + 1):
            nodes.update((layer, i, j) for i in range(x, X) for j in range(y, Y))
    labels = {}
    while nodes:
        start = min(nodes)
        queue = [start]
        while queue:
            v = queue.pop()
            if v in nodes:
                nodes.remove(v)
                labels[v] = start
                a, x, y = v
                queue.extend(vias.get(v, ()))
                queue.extend([(a, x+1, y), (a, x-1, y), (a, x, y+1), (a, x, y-1)])
    return labels


def compare(before, after):
    original, _, _ = inventory(before)
    final, _, _ = inventory(after)
    assert original["geometry"] == final["geometry"]
    assert terminals(before) == terminals(after)
    grid = original["geometry"]
    axes = before.getGCellGrid()
    xs = {x: i for i, x in enumerate(axes.getGridX())}
    ys = {y: i for i, y in enumerate(axes.getGridY())}
    assert list(xs) == list(after.getGCellGrid().getGridX())
    assert list(ys) == list(after.getGCellGrid().getGridY())
    updated = {n.getName(): n for n in after.getNets()}
    die = box_coords(before.getDieArea())
    assert die == box_coords(after.getDieArea())
    xs.setdefault(die[2], len(xs))
    ys.setdefault(die[3], len(ys))
    edits = {}
    for net in before.getNets():
        name = net.getName()
        a, b = shapes(net), shapes(updated[name])
        if a == b:
            continue
        assert not net.isSpecial() and net.getSigType() in ("SIGNAL", "CLOCK"), name
        assert not any(row[-3] or row[-2] for row in (*list(a-b), *list(b-a))), name
        assert original["records"][name]["deep"], name
        assert not final["records"].get(name, {}).get("deep"), name
        old, new = components(a, xs, ys), components(b, xs, ys)
        # All surviving branches in one old component must still reach one
        # another. In particular, retain every exterior cell on its own layer.
        labels = {}
        for v, component in old.items():
            _, x, y = v
            if x >= xs[grid["right"]] or y >= ys[grid["top"]]:
                assert v in new, (name, v)
            if v in new:
                assert labels.setdefault(component, new[v]) == new[v], (name, v)
        assert set(labels.values()) == set(new.values()), name
        edits[name] = dict(removed=sum((a-b).values()), added=sum((b-a).values()),
                           components_before=len(set(old.values())), components_after=len(set(new.values())))
    assert edits
    return dict(nets=len(updated), changed=edits)


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Requires assertions")
    old, new, result = map(Path, sys.argv[1:])
    techs = [Tech(), Tech()]
    designs = [Design(t) for t in techs]
    for d, path in zip(designs, (old, new)):
        d.readDb(str(path))
    report = compare(*(t.getDB().getChip().getBlock() for t in techs))
    report.update(original=file_hash(old), adjusted=file_hash(new))
    with result.open("x") as f:
        json.dump(report, f, indent=2, sort_keys=True)
        print(file=f)
