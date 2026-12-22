"""Distinguish an event present at time zero from the first timed edge."""
import unittest

from startup import reset_edge as edge


class Edge(unittest.TestCase):
    def test_one_falling_wire_and_no_ambiguity(self):
        line = "    (INTERCONNECT rst_n root.A (0.001:0.002:0.003) (0.002:0.003:0.004))"
        self.assertEqual(edge.source(line, "slow"), ("root.A", 4))
        self.assertEqual(edge.source(line, "fast"), ("root.A", 2))
        for bad in ["", line+"\n"+line, line.replace("rst_n", "other"),
                    line.replace("0.004", "0.0044"), line.replace("root.A", "root.B")]:
            with self.subTest(line=bad), self.assertRaises(ValueError):
                edge.source(bad, "slow")

    def test_require_every_pin_and_time(self):
        cold = ["INPUT 0 0", "SINK 0 182", "SINK 1 10413", "SINK 2 11012", "ALL 3"]
        warm = ["INPUT 20000 4", "SINK 0 186", "SINK 1 10417", "SINK 2 11016", "ALL 3"]
        expected = [186, 10417, 11016]
        self.assertEqual(edge.compare(cold, expected, 4, 0)["late"], 1)
        self.assertEqual(edge.compare(warm, expected, 4, 20000)["late"], 2)
        for bad in [warm[:-1], warm[:1]+warm[2:], warm[:1]+warm, warm+["FATAL"],
                    warm[:1]+["SINK 1 186"]+warm[2:], warm[:2]+["SINK 1 10416"]+warm[3:],
                    cold, ["INPUT 20000 0"]+warm[1:]]:
            with self.subTest(case=bad), self.assertRaises(ValueError):
                edge.compare(bad, expected, 4, 20000)


if __name__ == "__main__":
    unittest.main()
