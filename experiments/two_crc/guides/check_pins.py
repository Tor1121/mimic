# SPDX-License-Identifier: Apache-2.0
"""Replay real pin crossings and check connectivity with the original graph test."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "design3/layout/guides"))
import check as db
import runtime
db.guard = runtime


def make_block(name, case):
    geometry = case["geometry"]
    rows = case["protected_crossings"][name]["guides"]
    net = db.net(name, [db.guide(*r["layers"], *r["box"], terminal=r["terminal"],
                                jumper=r["jumper"], congested=r["congested"]) for r in rows])
    block = db.block([net])
    block.getInsts()[0].getBBox = lambda: db.box(*geometry["sram_box"])
    grid = block.getGCellGrid()
    grid.getGridX = grid.getGridY = lambda: range(0, 1200000, geometry["pitch"])
    return block, net


def paths(guides, pitch):
    # Independent expansion into unit wire edges and explicit inter-layer vias.
    rows = [(*row["layers"], *(k // pitch for k in row["box"])) for row in guides]
    edges = graph(rows)
    seen, stack = set(), [next(iter(edges))]
    while stack:
        pos = stack.pop()
        if pos not in seen:
            seen.add(pos)
            stack.extend(edges[pos] - seen)
    if seen != set(edges):
        raise ValueError("disconnected graph")
    return seen


class Pins(unittest.TestCase):
    def setUp(self):
        self.odb = db.FakeODB()
        context = patch.dict(sys.modules, {"odb": self.odb})
        context.start()
        self.addCleanup(context.stop)

    def test_pin_is_kept_and_crossing_removed(self):
        for name in case["protected_crossings"]:
            with self.subTest(net=name):
                block, net = make_block(name, case)
                guides = list(net.guides)
                log = StringIO()
                with redirect_stdout(log):
                    self.assertEqual(planner.detour(block), 1)
                rows = case["protected_crossings"][name]
                self.assertIn(name, log.getvalue())
                self.assertIn(str(tuple(rows["trigger"]["box"])), log.getvalue())
                self.assertIn("Metal2", log.getvalue())
                self.assertIn("terminal=True", log.getvalue())
                for g in guides:
                    if g.isConnectedToTerm():
                        self.assertTrue(any(g is kept for kept in net.guides))
                report, _, _ = runtime.inventory(block)
                self.assertFalse(report["records"][name]["deep"])
                self.assertEqual(planner.detour(block), 0)

    def test_every_connection(self):
        geom = case["geometry"]
        pitch = geom["pitch"]
        x, y, X, Y = geom["sram_box"]
        for name, row in case["protected_crossings"].items():
            for index in range(32):
                with self.subTest(net=name, index=index):
                    block, net = make_block(name, case)
                    # Preceding ordinary bridges exercise each bend position.
                    extra = [db.net(f"clk{i}", [
                        db.guide(2, 2, 72000, 72000, 79200, 360000),
                        db.guide(2, 3, 72000, 72000, 79200, 79200),
                        db.guide(3, 3, 72000, 72000, 302400, 79200)]) for i in range(index)]
                    block.getNets = lambda: extra + [net]
                    with redirect_stdout(StringIO()):
                        self.assertEqual(planner.detour(block), index + 1)
                    rebuilt = [runtime.guide_data(g, runtime.box_coords(g.getBox())) for g in net.guides]
                    for after in [rebuilt] + ([row["after"]] if "after" in row else []):
                        before = paths(row["guides"], pitch)
                        current = paths(after, pitch)
                        for _, i, j in before - current:
                            self.assertTrue(x < i*pitch < X-pitch and y < j*pitch < Y-pitch)
                        def access(rows):
                            return sorted((tuple(r["layers"]), tuple(r["box"]), r["congested"])
                                          for r in rows if r["terminal"])
                        self.assertEqual(access(row["guides"]), access(after))

    def test_unsafe_nets_do_not_reach_either_editor(self):
        for hazard in ("special", "jumper", "deep pin", "open branch", "supply"):
            with self.subTest(hazard=hazard):
                block, net = make_block(case["first"], case)
                # The ordinary nearby pass would also edit this remote short link.
                for g in [db.guide(2, 2, 360000, 72000, 374400, 79200),
                          db.guide(1, 2, 360000, 72000, 367200, 79200, terminal=True),
                          db.guide(1, 2, 367200, 72000, 374400, 79200, terminal=True)]:
                    g.net = net
                    net.guides.append(g)
                if hazard == "special":
                    net.isSpecial = lambda: True
                elif hazard == "supply":
                    net.getSigType = lambda: "POWER"
                elif hazard == "jumper":
                    net.guides[16].isJumper = lambda: True
                elif hazard == "deep pin":
                    net.guides[16].isConnectedToTerm = lambda: True
                before = runtime.fingerprint(net)
                with redirect_stdout(StringIO()):
                    self.assertEqual(planner.detour(block), 0)
                self.assertEqual(runtime.fingerprint(net), before)
                self.assertFalse(self.odb.edits)


if __name__ == "__main__":
    source = Path(sys.argv.pop(1)).resolve()
    case = json.loads(Path(sys.argv.pop(1)).read_bytes())
    sys.path.insert(0, str(source.parent))
    from test_obstacle import graph
    planner = db.module("planner", source)
    unittest.main()
