"""Elapsed routing time may vary. Other changes need an explanation."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from reserve import repeat


class SameRoute(unittest.TestCase):
    def test_changed_field_in_second_run(self):
        key = "global_route__fastroute__initial_rsmt_s"
        before = {"def": "layout.def", "metrics": {key: 1., "power": .23}}
        after = deepcopy(before)
        after["metrics"][key] = 2.
        delta = repeat.compare(before, after)
        self.assertEqual(delta, {"metrics": 2, "time_s": {key: [1., 2.]}})
        self.assertEqual(repeat.compare(after, after), {"metrics": 2, "time_s": {}})
        self.assertEqual(before["metrics"][key], 1.)
        for what in ("power", "path", "key", "extra", "type", "nonsense", "negative"):
            with self.subTest(what=what):
                other = deepcopy(after)
                if what == "power":
                    other["metrics"]["power"] += .000001
                if what == "path":
                    other["def"] = "other.def"
                if what == "key":
                    del other["metrics"][key]
                if what == "extra":
                    other["metrics"][key + "_other"] = 123
                if what == "type":
                    other["metrics"][key] = "2.0"
                if what == "nonsense":
                    other["metrics"][key] = float("nan")
                if what == "negative":
                    other["metrics"][key] = -1.
                with self.assertRaises(ValueError):
                    repeat.compare(before, other)

    def test_saved_47(self):
        record = json.loads((Path(repeat.__file__).parent / "repeat-47.json").read_bytes())
        self.assertEqual(record["request"], 47)
        first = record["interrupted"]
        self.assertEqual(len(first["route"]), 19)
        self.assertEqual(first["routing_violations"], [295, 255, 251, 28, 0])
        for field in ("route", "nl_sha256", "routing_violations"):
            self.assertEqual(first[field], record["repeated"][field])
            self.assertEqual(first[field], record["third"][field])
        delta = record["second_to_third"]
        self.assertEqual(delta["metrics"], 244)
        self.assertEqual(set(delta["time_s"]), repeat.RUN_TIMES)
        self.assertEqual(len(delta["time_s"]), 9)
        for numbers in delta["time_s"].values():
            self.assertNotEqual(*numbers)
