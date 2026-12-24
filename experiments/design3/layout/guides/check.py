# SPDX-License-Identifier: Apache-2.0
"""Synthetic guide objects with an operation log. No physical routing."""
import argparse
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import runpy
import sys
from types import SimpleNamespace as Obj
from unittest import TestCase, main
from unittest.mock import patch

import stage
import verify


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def box(x, y, X, Y):
    return Obj(xMin=lambda: x, yMin=lambda: y, xMax=lambda: X, yMax=lambda: Y)


def layer(level):
    return Obj(getRoutingLevel=lambda: level)


def guide(a, b, x, y, X, Y, *, terminal=False, jumper=False, congested=False):
    return Obj(getBox=lambda: box(x, y, X, Y), getLayer=lambda: layer(a),
               getViaLayer=lambda: layer(b), isConnectedToTerm=lambda: terminal,
               isJumper=lambda: jumper, isCongested=lambda: congested)


def net(name, guides, special=False, kind="SIGNAL"):
    iterm = Obj(getInst=lambda: Obj(getName=lambda: "cell"),
                getMTerm=lambda: Obj(getName=lambda: "A"))
    n = Obj(getName=lambda: name, getGuides=lambda: list(guides), isSpecial=lambda: special,
            getSigType=lambda: kind, getITerms=lambda: [iterm], getBTerms=lambda: [],
            guides=guides)
    for g in guides:
        g.net = n
    return n


def through():
    return [guide(2, 2, 20, 20, 30, 130, congested=True), guide(3, 3, 20, 20, 170, 30),
            guide(2, 3, 20, 20, 30, 30)]


def near():
    return [guide(2, 2, 140, 40, 160, 50),
            guide(1, 2, 140, 40, 150, 50, terminal=True),
            guide(1, 2, 150, 40, 160, 50, terminal=True)]


def ordinary():
    return [net("z-data", through()), net("x-turn", near()), net("a-clock", through(), kind="CLOCK")]


def sensitive():
    # A pin only on the rim must also freeze the unrelated turn outside.
    term = guide(2, 3, 50, 90, 60, 100, terminal=True)
    jump = guide(2, 3, 20, 20, 30, 30, jumper=True)
    return [net("b-rim", through()+[term]+near()),
            net("c-jump", through()+[jump]+near()),
            net("d-end", [guide(1, 2, 10, 90, 20, 100, terminal=True)]+near()),
            net("vss", [guide(3, 3, 20, 90, 170, 100)], special=True, kind="GROUND")]


def block(nets):
    sram = Obj(getMaster=lambda: Obj(isBlock=lambda: True), getName=lambda: "sram",
               getBBox=lambda: box(1, 3, 95, 99))
    grid = Obj(getGridX=lambda: range(0, 410, 10), getGridY=lambda: range(0, 410, 10))
    b = Obj(getInsts=lambda: [sram], getGCellGrid=lambda: grid, getNets=lambda: nets,
            getName=lambda: "chip", getRows=lambda: [], getDefUnits=lambda: 1000)
    tech = Obj(findLayer=lambda s: layer(int(s[-1])), getLayers=lambda: [],
               getDbUnitsPerMicron=lambda: 1000)
    b.getDb = lambda: Obj(getTech=lambda: tech, getChip=lambda: Obj(getBlock=lambda: b),
                          getLibs=lambda: [])
    return b


class FakeODB:
    Rect = staticmethod(box)

    def __init__(self):
        self.edits = []

    def dbGuide_destroy(self, g):
        self.edits.append(("destroy", g.net.getName(), guard.box_coords(g.getBox())))
        g.net.guides[:] = [obj for obj in g.net.guides if obj is not g]

    def dbGuide_create(self, net, lo, hi, rect, congested):
        shape = (lo.getRoutingLevel(), hi.getRoutingLevel(), *guard.box_coords(rect))
        self.edits.append(("create", net.getName(), shape, congested))
        g = guide(*shape, congested=congested)
        g.net = net
        net.guides.append(g)


class Checks(TestCase):
    def setUp(self):
        self.path = scratch / self._testMethodName
        self.path.mkdir()
        self.db = self.path / "input.odb"
        self.db.write_bytes(b"Synthetic database")
        self.out = self.path / "guide-audit.json"
        self.odb = FakeODB()
        patcher = patch.dict(sys.modules, {"odb": self.odb})
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_guard(self, nets):
        guard.run(guard, stage.ORIGINAL, block(nets), self.db, self.out)
        return json.loads(self.out.read_bytes())

    def test_filtered_planner(self):
        reference = ordinary()
        legacy.detour(block(reference))
        edits, self.odb.edits = self.odb.edits, []
        self.assertEqual({e[1] for e in edits}, {"z-data", "x-turn", "a-clock"})
        editable, frozen = ordinary(), sensitive()
        before = [guard.fingerprint(n) for n in frozen]
        report = self.run_guard(editable + frozen)
        self.assertEqual(report["status"], "applied")
        self.assertEqual(report["counts"], dict(outside=1, detour=2, preserve=3,
                                                special=1, reject=0, rim=0))
        self.assertEqual([guard.fingerprint(n) for n in frozen], before)
        self.assertEqual(self.odb.edits, edits)
        self.assertEqual([guard.fingerprint(n) for n in editable],
                         [guard.fingerprint(n) for n in reference])
        self.assertEqual(report["records"]["b-rim"]["iterms"], [["cell", "A"]])
        self.assertTrue(any(g["jumper"] and g["deep"]
                            for g in report["records"]["c-jump"]["blocked"]))
        self.odb.edits.clear()
        self.out = self.path / "second.json"
        self.assertEqual(self.run_guard(editable + frozen)["counts"]["detour"], 0)
        self.assertEqual(self.odb.edits, [])

    def test_reject_before_first_edit(self):
        for special, kind in ((True, "SIGNAL"), (False, "POWER"), (False, "GROUND")):
            self.out = self.path / (kind + ".json")
            bad = net("bad", through(), special=special, kind=kind)
            with self.assertRaisesRegex(ValueError, "Deep special"):
                self.run_guard(ordinary() + [bad] + sensitive())
            report = json.loads(self.out.read_bytes())
            self.assertEqual(report["status"], "refused")
            self.assertEqual(report["counts"]["reject"], 1)
            self.assertEqual(report["records"]["c-jump"]["action"], "preserve")
            self.assertEqual(self.odb.edits, [])

    def test_bad_late_crossing(self):
        with self.assertRaisesRegex(ValueError, "both edges"):
            self.run_guard(ordinary() + [net("zz", through()[:1])])
        self.assertEqual(self.odb.edits, [])
        self.assertEqual(json.loads(self.out.read_bytes())["status"], "refused")

    def test_incomplete_data(self):
        for nets in ([], [net("empty", [])], ordinary()+ordinary(),
                     ordinary()+[net("missing", [guide(2, 3, 20, 20, 30, 30, jumper=None)])]):
            with self.assertRaises(ValueError):
                self.run_guard(nets)
            self.assertFalse(self.out.exists())
            self.assertEqual(self.odb.edits, [])

    def test_pre_global_routing(self):
        b = block(ordinary())
        for grid in (None, Obj(getGridX=lambda: [0], getGridY=lambda: [0])):
            b.getGCellGrid = lambda: grid
            with self.assertRaisesRegex(ValueError, "GCell grid"):
                guard.run(guard, stage.ORIGINAL, b, self.db, self.out, inspect_only=True)
            self.assertFalse(self.out.exists())
            self.assertEqual(self.odb.edits, [])

    def test_fingerprint_catches_a_lost_duplicate(self):
        nets = sensitive()
        def wrong(_):
            nets[1].guides.pop(3)
            return 0
        with patch.object(guard, "detour", wrong), self.assertRaisesRegex(ValueError, "c-jump"):
            self.run_guard(nets)
        self.assertEqual(json.loads(self.out.read_bytes())["status"], "refused")

    def test_stage_and_integrity(self):
        other = self.path / "overlay"
        damaged = self.path / "obstacle.py"
        damaged.write_bytes(source.read_bytes()+b"\n")
        with self.assertRaisesRegex(ValueError, "digest"):
            stage.stage(damaged, other)
        self.assertFalse(other.exists())
        stage.stage(source, other)
        with self.assertRaises(FileExistsError):
            stage.stage(source, other)
        for name in ("manifest.json", "obstacle.py"):
            path = other / name
            data = path.read_bytes()
            path.write_bytes(data+b"\n")
            with self.assertRaisesRegex(ValueError, "Changed overlay"):
                stage.stage(source, other, check=True)
            path.write_bytes(data)
        (other / "manifest.json").unlink()
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            stage.stage(source, other, check=True)

    def invoke(self, nets, *args, reader=None):
        b = block(nets)
        tech = Obj(getDB=b.getDb)
        design = Obj(readDb=lambda p: self.assertEqual(p, str(self.db)),
                     writeDb=lambda p: Path(p).write_bytes(b"output"))
        api = Obj(Tech=lambda: tech, Design=lambda _: design)
        with patch.dict(sys.modules, {"openroad": api}), patch.object(sys, "argv",
                [str(overlay), *map(str, args)]):
            if reader:
                # OdbReader and click_odb are real. Only table rendering, unused
                # by this step, and the OpenROAD C++ objects are test doubles.
                with patch.dict(sys.modules, {"rich": Obj(), "rich.table": Obj(Table=object)}):
                    sys.modules["reader"] = module("reader", reader)
                    runpy.run_path(str(overlay), run_name="__main__")
            else:
                runpy.run_path(str(overlay), run_name="__main__")

    def test_inspection_only(self):
        def inspect(digest):
            self.invoke(ordinary()+sensitive(), "--inspect-only", self.db, digest, self.out)
        with self.assertRaisesRegex(ValueError, "digest"):
            inspect("0"*64)
        self.assertFalse(self.out.exists())
        digest = sha256(self.db.read_bytes()).hexdigest()
        inspect(digest)
        report = json.loads(self.out.read_bytes())
        self.assertEqual(report["status"], "inspected")
        self.assertEqual(report["input_odb"], digest)
        self.assertEqual(report["overlay"], guard.file_hash(overlay))
        with self.assertRaises(FileExistsError):
            inspect(digest)
        self.assertEqual(self.odb.edits, [])

    def test_receipt(self):
        report = self.run_guard(ordinary()+sensitive())
        repair = self.path / "repair.json"
        repair.write_text(json.dumps({"state_in": {"odb": report["input_odb"]}}))
        args = source, overlay.parent, self.out, repair
        self.assertFalse(verify.verify(*args)["checked_capture"])
        inspected = self.path / "inspected.json"
        self.invoke(ordinary()+sensitive(), "--inspect-only", self.db,
                    report["input_odb"], inspected)
        self.assertTrue(verify.verify(*args, self.db, inspected)["checked_capture"])
        with self.assertRaisesRegex(ValueError, "Provide both"):
            verify.verify(*args, self.db)
        with self.assertRaisesRegex(ValueError, "Provide both"):
            verify.verify(*args, inspection=inspected)
        with self.assertRaisesRegex(ValueError, "Different captured"):
            verify.verify(*args, repair, inspected)
        with self.assertRaisesRegex(ValueError, "Inspection does not"):
            verify.verify(*args, self.db, self.out)
        for field, value in (("overlay", "a"*64), ("input_odb", "f"*64),
                             ("status", "refused"), ("inspect_only", True), ("records", {})):
            self.out.write_text(json.dumps(dict(report, **{field: value})))
            with self.assertRaises(ValueError):
                verify.verify(*args)
        report["records"]["c-jump"]["action"] = "detour"
        self.out.write_text(json.dumps(report))
        with self.assertRaisesRegex(ValueError, "decision"):
            verify.verify(*args)
        report["records"]["c-jump"].update(action="preserve", iterms=None)
        self.out.write_text(json.dumps(report))
        with self.assertRaisesRegex(ValueError, "terminals"):
            verify.verify(*args)
        self.out.write_text('{"field":1,"field":2}')
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            verify.verify(*args)

    def test_real_reader_callback(self):
        if not reader_path:
            self.skipTest("Pass --reader to also exercise the LibreLane Click callback")
        out = self.path / "adjusted.odb"
        def flow(nets):
            self.invoke(nets, "--input-lef", "sample.lef", "--output-odb", out,
                        self.db, reader=reader_path)
        with self.assertRaisesRegex(ValueError, "Deep special"):
            flow(ordinary()+[net("bad", through(), special=True)])
        self.assertFalse(out.exists())
        self.assertEqual(self.odb.edits, [])
        self.out.rename(self.path / "refused.json")
        with self.assertRaises(SystemExit) as result:
            flow(ordinary()+sensitive())
        self.assertEqual(result.exception.code, 0)
        self.assertEqual(out.read_bytes(), b"output")
        self.assertEqual(json.loads(self.out.read_bytes())["status"], "applied")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("scratch", type=Path)
    p.add_argument("--reader", type=Path)
    args = p.parse_args()
    source, scratch, reader_path = args.source, args.scratch, args.reader
    scratch.mkdir(exist_ok=False)
    folder = scratch / "overlay"
    stage.stage(source, folder)
    stage.stage(source, folder, check=True)
    overlay = folder / "obstacle.py"
    legacy = module("legacy", source)
    guard = module("guard", overlay)
    main(argv=[sys.argv[0], "-v"])
