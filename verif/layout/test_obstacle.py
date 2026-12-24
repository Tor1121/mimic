"""Routing over SRAM must leave both sides connected outside the obstruction."""
from collections import defaultdict
from unittest import TestCase

from obstacle import Guide, bridge


def graph(guides):
    edges = defaultdict(set)

    def add(a, b):
        edges[a].add(b)
        edges[b].add(a)

    for a, b, x, y, X, Y in guides:
        if a == b:
            if a == 3:
                assert Y == y + 1
                for k in range(x, X - 1):
                    add((a, k, y), (a, k + 1, y))
            else:
                assert X == x + 1
                for k in range(y, Y - 1):
                    add((a, x, k), (a, x, k + 1))
        else:
            assert b == a + 1 and X == x + 1 and Y == y + 1
            add((a, x, y), (b, x, y))
    return edges


class Obstacle(TestCase):
    def test_multiple_entries_and_both_vertical_layers(self):
        original = [Guide(2, 2, 1, 1, 2, 12), Guide(4, 4, 2, 3, 3, 9),
                    Guide(3, 3, 1, 4, 15, 5), Guide(3, 3, 2, 3, 9, 4),
                    Guide(2, 3, 1, 4, 2, 5), Guide(3, 4, 2, 3, 3, 4)]
        for n in range(32):
            with self.subTest(n=n):
                new = bridge(original, 7, 6, 1, n)
                self.assertTrue(all(b.x >= 7 or b.y >= 6 for b in new))
                edges = graph(new)
                start = (2, 1, 11)
                seen, visit = {start}, [start]
                while visit:
                    for node in edges[visit.pop()] - seen:
                        seen.add(node)
                        visit.append(node)
                self.assertTrue({(4, 2, 8), (3, 14, 4), (3, 8, 3)} <= seen)
                self.assertEqual(seen, set(edges))
                self.assertEqual(new, bridge(list(reversed(original)), 7, 6, 1, n))

    def test_no_shortcut_through_an_edge_pin(self):
        with self.assertRaisesRegex(ValueError, "pin"):
            bridge([Guide(1, 2, 0, 0, 1, 1)], 7, 6, 1, 0)
        with self.assertRaisesRegex(ValueError, "both"):
            bridge([Guide(3, 3, 1, 3, 20, 4)], 7, 6, 1, 0)
        with self.assertRaisesRegex(ValueError, "direction"):
            bridge([Guide(2, 2, 1, 2, 20, 3)], 7, 6, 1, 0)
