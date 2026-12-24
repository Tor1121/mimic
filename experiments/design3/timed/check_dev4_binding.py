# SPDX-License-Identifier: Apache-2.0
"""Test E1 and dev4 archive joins with local data. No route, netlist build or simulation."""
from copy import deepcopy
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory
import unittest

import binding as B
from check_binding import fixture
from validate import COMMANDS, COUNT


def read(d, name):
    return json.loads((d / (name + ".json")).read_bytes())


def write(d, name, record):
    (d / (name + ".json")).write_text(json.dumps(record))


def dev4_fixture(d, *, variant="e1", repeat=False, corner="slow", resumed=False):
    """Extend disposable archive data. Keep the original test generator intact."""
    args = fixture(d, repeat)
    ref = read(d, "verified")
    report = read(d, "timing")
    result = read(d, "result")
    identity = read(B.LAB, "identity")["variants"][variant]
    common = dict(variant=variant, source=identity["src"])
    report.update(common)
    grid = {key + "_sha256": ref["verified_sha256"][key] for key in ("odb", "sdc")}
    power = dict(toolchain=B.DEV4, grid=grid, resumed=False,
                 step_sha256={"openroad-stapostpnr": ref["corners"]["sta_sha256"]})
    ref.update(common, staged_tree=identity["tree"], toolchain=B.DEV4,
               power=power, reported_checks=dict(power=0))
    if resumed:
        ref["ordinary"] = deepcopy(ref)
        power["resumed"] = True
    result.update(variant=variant, models=B.MODELS, state=COUNT[variant], latches=2963,
                  reference=B.REFERENCE, commands_sha256=COMMANDS)
    if corner == "fast":
        path = d / "corner.sdf.gz" if repeat else args["sdf"]
        raw = gzip.decompress(path.read_bytes()) if repeat else path.read_bytes()
        raw = raw.replace(b"1.080", b"1.320").replace(b"125.000", b"-40.000")
        result["timing"]["corner"] = result["corner"] = "fast"
        digest = sha256(raw).hexdigest()
        result["sdf_sha256"] = report["corners"][B.FAST]["sdf"] = digest
        if repeat:
            path.write_bytes(gzip.compress(raw))
        else:
            path.write_bytes(raw)
            report["corners"][B.FAST]["original"] = digest
            manifest = read(d, "final-hashes")
            manifest[f"final/sdf/{B.FAST}/{B.TOP}__{B.FAST}.sdf"] = digest
            write(d, "final-hashes", manifest)
    for name, record in (("verified", ref), ("timing", report), ("result", result)):
        write(d, name, record)
    return dict(args, corner=corner, require_dev4=True)


class Dev4Binding(unittest.TestCase):
    def test_reader_pins(self):
        layout = run_path(str(B.LAB / "layout" / "dev4.py"))
        self.assertEqual(B.DEV4, layout["identify"]())
        self.assertEqual(B.STATE, COUNT)
        self.assertEqual(B.COMMANDS, COMMANDS)
        self.assertEqual(B.REFERENCE, run_path(str(B.LAB / "timed" / "run.py"))["ORIGINAL"])

    @unittest.skipUnless(os.environ.get("D3_DEV4_PDK"), "Supply D3_DEV4_PDK to read local kit files")
    def test_installed_models(self):
        from run import pdk
        from unittest.mock import patch
        root = Path(os.environ["D3_DEV4_PDK"]).resolve()
        layout = run_path(str(B.LAB / "layout" / "dev4.py"))
        lef = root / layout["PDK"] / layout["LEF"]
        self.assertEqual(sha256(lef.read_bytes()).hexdigest(), B.DEV4["lef_sha256"])
        with patch.dict(os.environ, PDK_ROOT=str(root)):
            paths = pdk()
        self.assertEqual(len(paths), 4)
        self.assertEqual({p.name: sha256(p.read_bytes()).hexdigest() for p in paths}, B.MODELS)

    def test_current(self):
        for variant in ("e1", "c2"):
            for repeat in (False, True):
                for corner in ("slow", "fast"):
                    with self.subTest(variant=variant, repeat=repeat, corner=corner), TemporaryDirectory() as tmp:
                        args = dev4_fixture(Path(tmp), variant=variant, repeat=repeat,
                                           corner=corner, resumed=(corner == "fast"))
                        got = B.check(**args)
                        self.assertEqual(got["variant"], variant)
                        self.assertEqual(got["repeated"], repeat)
                        self.assertTrue(got["models_checked"] and got["manifest_checked"])
                        self.assertFalse(got["historical"])
                        self.assertEqual(got["toolchain_version"], "3.1.0.dev4")
                        (Path(tmp) / "result.json").unlink()
                        self.assertFalse(B.check(**args, timing_only=True)["models_checked"])

    def test_changed_records(self):
        with TemporaryDirectory() as tmp:
            d = Path(tmp)
            args = dev4_fixture(d, resumed=True)
            damage = [
                ("verified", ("staged_tree",), "0" * 40),
                ("verified", ("historical",), True),
                ("verified", ("toolchain_version",), B.LEGACY),
                ("verified", ("power", "toolchain", "pdk"), "1" * 40),
                ("verified", ("power", "grid", "odb_sha256"), "2" * 64),
                ("verified", ("power", "grid", "sdc_sha256"), "3" * 64),
                ("verified", ("power", "step_sha256", "openroad-stapostpnr"), "4" * 64),
                ("verified", ("power", "resumed"), False),
                ("verified", ("reported_checks", "power"), 1),
                ("verified", ("ordinary", "toolchain", "version"), B.LEGACY),
                ("verified", ("ordinary", "variant"), "c2"),
                ("result", ("state",), 5724),
                ("result", ("latches",), 2962),
                ("result", ("reference",), "0" * 40),
                ("result", ("commands_sha256",), "0" * 64),
                ("result", ("models",), {}),
                ("result", ("models", "other.v"), "f" * 64),
            ]
            damage.extend(("verified", ("toolchain", k), "other") for k in B.DEV4)
            damage.extend(("result", ("models", k), "5" * 64) for k in B.MODELS)
            for name, keys, value in damage:
                with self.subTest(name=name, keys=keys):
                    saved = read(d, name)
                    row = changed = deepcopy(saved)
                    for k in keys[:-1]:
                        row = row[k]
                    row[keys[-1]] = value
                    write(d, name, changed)
                    with self.assertRaises(ValueError):
                        B.check(**args)
                    write(d, name, saved)
            for name in ("verified", "timing"):
                changed = read(d, name)
                changed["source"] = "a" * 40
                write(d, name, changed)
            with self.assertRaisesRegex(ValueError, "staged source"):
                B.check(**args)

    def test_legacy_and_downgrade(self):
        with TemporaryDirectory() as tmp:
            args = fixture(Path(tmp), False)
            old = B.check(**args)
            self.assertTrue(old["historical"])
            self.assertFalse(old["models_checked"])
            with self.assertRaisesRegex(ValueError, "dev4"):
                B.check(**args, require_dev4=True)
        for variant in ("e1", "c2"):
            with TemporaryDirectory() as tmp:
                d = Path(tmp)
                args = dev4_fixture(d, variant=variant)
                ref = read(d, "verified")
                del ref["toolchain"]
                write(d, "verified", ref)
                with self.assertRaisesRegex(ValueError, "dev4"):
                    B.check(**dict(args, require_dev4=False))
                del ref["power"], ref["reported_checks"]
                write(d, "verified", ref)
                with self.assertRaisesRegex(ValueError, "dev4"):
                    B.check(**dict(args, require_dev4=(variant == "c2")))


if __name__ == "__main__":
    unittest.main()
