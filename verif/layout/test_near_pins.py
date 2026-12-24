"""Connect close pin pairs on the horizontal routing layer."""
import unittest

from obstacle import Guide, sideways
from test_obstacle import graph


def via(layer, x, y):
    return Guide(layer, layer + 1, x, y, x + 1, y + 1)


class AdjacentPins(unittest.TestCase):
    def test_connect_adjacent_branches_without_moving_either_pin(self):
        turn = Guide(2, 2, 4, 6, 6, 7)
        for left, right in ((5, 5), (7, 6), (6, 5), (6, 6)):
            with self.subTest(rows=(left, right)):
                # The long trunk on Metal4 already has a stack of vias
                # at the bend. Keep that stack, even if one is redundant.
                pins = [via(1, 4, left), via(1, 5, right)]
                layers = {turn, *pins, via(2, 4, 6), via(3, 4, 6),
                          Guide(4, 4, 4, min(left, 6), 5, 12),
                          via(2, 4, left), via(3, 4, left)}
                if right != 6:
                    layers.add(Guide(2, 2, 5, right, 6, 7))
                removed, moves = sideways(layers, {turn}, 1)
                self.assertEqual(removed, {turn})
                self.assertEqual(moves, {Guide(3, 3, 4, 6, 6, 7), via(2, 5, 6)})
                after = (layers - {turn}) | moves
                edges = graph(after)
                seen, stack = set(), [(4, 4, 11)]
                while stack:
                    here = stack.pop()
                    seen.add(here)
                    stack.extend(edges[here] - seen)
                self.assertEqual(seen, set(edges))
                self.assertTrue({(1, 4, left), (1, 5, right)} <= seen)
                self.assertEqual(sideways(after, set(), 1), (set(), set()))

    def test_do_not_change_a_terminal_or_distant_crossing(self):
        horizontal = Guide(2, 2, 40, 60, 60, 70)
        left = Guide(1, 2, 40, 60, 50, 70)
        right = Guide(1, 2, 50, 60, 60, 70)
        sides = {horizontal, left, right}
        self.assertEqual(sideways(sides, set(), 10), (set(), set()))
        self.assertEqual(sideways(sides, {horizontal}, 10)[1],
                         {Guide(3, 3, 40, 60, 60, 70),
                          Guide(2, 3, 40, 60, 50, 70), Guide(2, 3, 50, 60, 60, 70)})
        for other in (right._replace(y=80, Y=90), left, horizontal._replace(low=3, high=3)):
            self.assertEqual(sideways({horizontal, left, other}, {horizontal}, 10),
                             (set(), set()))
