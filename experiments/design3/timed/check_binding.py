# SPDX-License-Identifier: Apache-2.0
"""Offline controls for direct and regenerated timing archives. No simulator or flow."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from binding import check, CORNERS, FAST, SLOW, TYP, SPEF, TOP


def sha(text):
    return sha256(text.encode()).hexdigest()


def fixture(d, repeat=True):
    delay = f"""(DELAYFILE
 (SDFVERSION "3.0")
 (DESIGN "{TOP}")
 (DATE "later")
 (VENDOR "fixture")
 (PROGRAM "STA")
 (VERSION "3.1.0")
 (DIVIDER .)
 (VOLTAGE 1.080::1.080)
 (PROCESS "1.000::1.000")
 (TEMPERATURE 125.000::125.000)
 (TIMESCALE 1ns)
)
"""
    views = {k: sha(k) for k in ("nl", "def", "odb", "sdc", "lef", "gds")}
    base = dict(source="5"*40, variant="d2", initial=50.0)
    original = dict(sta_sha256=sha("sta"), nl_sha256=views["nl"])
    proof = dict(base, clock_ns=20.833333, verified_sha256=views, corners=original)
    report = dict(base, views=views, spef=sha("extraction"), corners={})
    manifest = {f"final/{k}/{TOP}." + ("nl.v" if k == "nl" else k): v for k, v in views.items()}
    manifest["final/spef/nom/" + SPEF] = report["spef"]
    before = {k.split("/")[1]: f"/abs/chip/runs/wokwi/{k}" for k in manifest
              if k.split("/")[1] in ("nl", "def", "sdc", "odb")}
    before.update(spef={"nom_*": "/abs/chip/delay-files-in/" + SPEF}, metrics={})
    step = "/abs/chip/runs/delay-files/01-openroad-stapostpnr/"
    after = dict(before, sdf={}, lib={}, metrics={})
    metrics = after["metrics"]
    for n, name in enumerate(CORNERS):
        slack = dict(setup_ns=n+0.75, hold_ns=0.50-0.1*n)
        original[name] = dict(slack, hold=0, setup=0, slew=0, cap=0, fanout=0, unexplained=0)
        raw = delay if name == SLOW else name
        old = sha("old-" + raw if repeat else raw)
        report["corners"][name] = dict(slack, original=old, sdf=sha(raw), same_file=not repeat)
        manifest[f"final/sdf/{name}/{TOP}__{name}.sdf"] = old
        for key in ("sdf", "lib"):
            after[key][name] = f"{step}{name}/{TOP}__{name}.{key}"
        tail = "__corner:" + name
        for arc in ("setup", "hold"):
            prefix = "timing__" + arc
            metrics[prefix + "__ws" + tail] = slack[arc + "_ns"]
            for label in ("__wns", "__tns", "_vio__count", "_r2r_vio__count"):
                metrics[prefix + label] = metrics[prefix + label + tail] = 0
        for kind in ("slew", "cap", "fanout"):
            key = "design__max_" + kind + "_violation__count"
            metrics[key] = metrics[key + tail] = 0
        key = "timing__unannotated_net_filtered__count"
        metrics[key] = metrics[key + tail] = 0
    metrics.update(timing__setup__ws=0.75, timing__hold__ws=0.30)
    result = dict(variant="d2", corner="slow", timing=dict(corner="slow"),
                  nl_sha256=views["nl"], sdf_sha256=sha(delay))
    data = {"verified": proof, "timing": report, "result": result, "final-hashes": manifest}
    if repeat:
        data.update({"repeat-state_in": before, "repeat-state_out": after})
        (d / "repeat.log").write_text("\n".join(("OpenROAD.STAPostPNR", *CORNERS, "Flow complete.")))
        (d / "corner.sdf.gz").write_bytes(gzip.compress(delay.encode()))
    else:
        (d / "original.sdf").write_text(delay)
    for name, obj in data.items():
        (d / (name + ".json")).write_text(json.dumps(obj))
    return dict(directory=d, corner="slow", manifest=d / "final-hashes.json",
                sdf=None if repeat else d / "original.sdf")


class Binding(unittest.TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name)

    def test_direct(self):
        args = fixture(self.root, False)
        self.assertTrue(check(**args)["same_file"])
        with self.assertRaisesRegex(ValueError, "Supply"):
            check(**dict(args, sdf=None))
        with self.assertRaisesRegex(ValueError, "Wrong delay corner"):
            check(**dict(args, corner="fast"))
        (self.root / "repeat.log").write_text("left over")
        with self.assertRaisesRegex(ValueError, "Missing"):
            check(**args)

    def test_repeat(self):
        args = fixture(self.root)
        answer = check(**args)
        self.assertTrue(answer["repeated"] and answer["simulator_bound"])
        for name in ("repeat.log", "repeat-state_in.json", "repeat-state_out.json", "corner.sdf.gz"):
            with self.subTest(name=name):
                path = self.root / name
                save = path.read_bytes()
                path.unlink()
                with self.assertRaisesRegex(ValueError, "Missing"):
                    check(**args)
                path.write_bytes(save)
        path = self.root / "result.json"
        path.unlink()
        with self.assertRaises(FileNotFoundError):
            check(**args)
        self.assertFalse(check(**args, timing_only=True)["simulator_bound"])

    def test_corruption(self):
        args = fixture(self.root)
        for file, keys, value, message in [
                ("verified", ("corners", FAST, "cap"), 2, "cap"),
                ("verified", ("corners", SLOW, "hold_ns"), 0.51, "Changed original"),
                ("timing", ("corners", TYP, "same_file"), True, "Bad SDF record"),
                ("timing", ("variant",), "c2", "Route"),
                ("timing", ("views", "odb"), sha("other"), "Route"),
                ("final-hashes", ("final/nl/" + TOP + ".nl.v",), sha("stale"), "Original digest"),
                ("timing", ("spef",), sha("other"), "Original digest"),
                ("timing", ("corners", TYP, "original"), sha("stale"), "Original digest"),
                ("repeat-state_in", ("metrics",), {"old": 1}, "initial"),
                ("repeat-state_in", ("nl",), "/abs/../chip/runs/wokwi/final/nl/a", "Malformed"),
                ("repeat-state_out", ("spef", "nom_*"), "/abs/chip/wrong", "Changed input"),
                ("repeat-state_out", ("sdf", TYP), "/abs/chip/stale", "Changed input"),
                ("repeat-state_out", ("metrics", "timing__hold__ws"), 0.31, "Changed worst"),
                ("repeat-state_out", ("metrics", "timing__hold__ws__corner:" + FAST), 0.51, "Changed"),
                ("repeat-state_out", ("metrics", "timing__setup_r2r_vio__count__corner:" + TYP), 1,
                 "nonzero"),
                ("repeat-state_out", ("metrics", "timing__unannotated_net_filtered__count"), 1,
                 "nonzero"),
                ("result", ("sdf_sha256",), sha("stale"), "simulator"),
                ("result", ("nl_sha256",), sha("other"), "simulator"),
                ("result", ("timing", "corner"), "fast", "simulator")]:
            with self.subTest(file=file, keys=keys):
                path = self.root / (file + ".json")
                saved = path.read_bytes()
                target = data = json.loads(saved)
                for key in keys[:-1]:
                    target = target[key]
                target[keys[-1]] = value
                path.write_text(json.dumps(data))
                with self.assertRaisesRegex(ValueError, message):
                    check(**args)
                path.write_bytes(saved)

    def test_partial_bytes(self):
        args = fixture(self.root)
        path = self.root / "corner.sdf.gz"
        old = path.read_bytes()
        path.write_bytes(old[:-1])
        with self.assertRaises(EOFError):
            check(**args)
        path.write_bytes(gzip.compress(gzip.decompress(old) + b"extra"))
        with self.assertRaisesRegex(ValueError, "Wrong delay digest"):
            check(**args)
        path.write_bytes(old)
        (self.root / "repeat.log").write_text("aborted")
        with self.assertRaisesRegex(ValueError, "Incomplete timing log"):
            check(**args)
        (self.root / "timing.json").write_text('{"variant":"c2","variant":"d2"}')
        with self.assertRaisesRegex(ValueError, "Repeated JSON field"):
            check(**args)


if __name__ == "__main__":
    unittest.main()
