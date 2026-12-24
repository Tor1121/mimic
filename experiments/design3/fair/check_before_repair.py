# SPDX-License-Identifier: Apache-2.0
"""Reject ambiguous pairs and stale timing slots, using synthetic numbers only."""
import json
import unittest

import before_repair as b


def files(which=None):
    base = {b.CELLS: 40001, b.AREA: 600100, b.MACRO: 79673.7, b.SEQUENTIAL: 5535,
            "design__instance__count__macros": 1, "design__instance__count__class:clock_gate_cell": 40}
    synth = {"design__instance__count": 30417, "design__instance__area": 458173}
    # Carry an old corner in the global state to make accidentally using
    # mixed stages observable. The new extracted result has independent STA.
    global_state = {**base, b.SETUP: 5, b.HOLD: .4, b.SETUP+"__corner:"+b.SLOW: -130,
                    b.SETUP+"__corner:"+b.TYP: 5, b.HOLD+"__corner:"+b.TYP: .4}
    trial = {**base, b.SETUP: -.81, b.HOLD: .17, "route__wirelength": 3010000,
             "route__drc_errors": 0, "timing__unannotated_net_filtered__count": 0,
             "timing__setup_vio__count": 2, "timing__hold_vio__count": 0}
    for corner, setup, hold in zip(b.CORNERS, (-.81, 3, 6), (.8, .33, .17), strict=True):
        suffix = "__corner:" + corner
        trial[b.SETUP+suffix], trial[b.HOLD+suffix] = setup, hold
        trial["timing__setup_vio__count"+suffix] = 2 if setup < 0 else 0
        trial["timing__hold_vio__count"+suffix] = 0
    sent = {"metrics": global_state, "odb": "input"}
    received = sent.copy()
    if which == "transfer":
        received["odb"] = "another"
    if which == "clock":
        trial["design__instance__count__class:clock_gate_cell"] += 1
    if which == "sequential":
        trial[b.SEQUENTIAL] -= 1
    if which == "macro":
        trial[b.MACRO] /= 2
    if which == "typical":
        global_state[b.SETUP] = -130
    if which == "minimum":
        trial[b.HOLD] = .33
    if which == "stale":
        trial[b.HOLD+"__corner:"+b.FAST] = -.12
    if which == "violations":
        trial["timing__setup_vio__count"] += 4
    if which == "unannotated":
        trial["timing__unannotated_net_filtered__count"] = 1
    values = ({"metrics": synth}, {"metrics": base}, sent, received, trial)
    return {k: json.dumps(v).encode() for k, v in zip(b.EARLY, values, strict=True)}


class CheckPair(unittest.TestCase):
    def test_separate_stages(self):
        r = b.extract(files(), 5535)
        self.assertEqual(r["global_typ_setup_ns"], 5)
        self.assertEqual((r["setup_ns"], r["hold_ns"], r["setup_violations"]), (-.81, .17, 2))

    def test_altered(self):
        for which in ("transfer", "clock", "sequential", "macro", "typical", "minimum",
                      "stale", "violations", "unannotated"):
            with self.subTest(which=which), self.assertRaises(ValueError):
                b.extract(files(which), 5535)

    def test_actual_start(self):
        real = (b.HERE / "evidence/control46.log.txt").read_text()
        self.assertEqual(b.placement(real), 46)
        with self.assertRaises(ValueError):
            b.placement(real.replace("0.4600", "0.4700"))
        with self.assertRaises(ValueError):
            b.placement(real.replace("0.4000", "0.4600"))


if __name__ == "__main__":
    unittest.main()
