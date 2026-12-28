# SPDX-License-Identifier: Apache-2.0
"""The guide pass with Metal1: what it draws around the memory is one connected
path, joins every wire that left the memory, and stays outside it."""
import pytest

if __package__:
    from . import obstacle as o
else:
    import obstacle as o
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


UP = [G(2, 2, 50, 100, 60, 250), G(4, 4, 20, 100, 30, 230)]


def check(sides, index, up=UP):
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


@pytest.mark.parametrize("sides", ([one], [three], [one, three], [one, G(1, 1, 70, 120, 130, 130)]))
def test_the_new_path_is_one_piece_outside_the_memory(sides):
    for index in range(160):
        check(sides, index)


@pytest.mark.parametrize("up,sides", (
    (UP, []), ([UP[0], G(2, 2, 90, 100, 100, 210)], []), ([UP[1], G(4, 4, 90, 0, 100, 400)], []),
    ([], [one, three]), ([], [one, G(1, 1, 70, 120, 130, 130)]), ([], [three, G(3, 3, 0, 180, 110, 190)])))
def test_a_path_that_comes_back_out_through_the_same_edge(up, sides):
    """The wire turned round above the memory. Now it turns outside."""
    for index in range(160):
        check(sides, index, up)


@pytest.mark.parametrize("lone", ([one], [UP[0]]))
def test_one_crossing_alone_is_refused(lone):
    with pytest.raises(ValueError, match="both edges, or two of one"):
        o.bridge(lone, RIGHT, TOP, P, 0)


@pytest.mark.parametrize("bad", (G(1, 1, 60, 50, 300, 80), G(0, 0, 60, 50, 300, 60), G(1, 3, 60, 50, 300, 60)))
def test_a_wire_it_does_not_understand_is_refused(bad):
    with pytest.raises(ValueError):
        check([bad], 0)
