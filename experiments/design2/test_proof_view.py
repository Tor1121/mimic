"""An extra name in a waveform may not change even one real bit of the chip."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from candidate_a import proof_view as view


HERE = Path(__file__).resolve().parent


class View(unittest.TestCase):
    def test_compare_actual_inputs_including_repeated_cells(self):
        cell = dict(type="$and", port_directions=dict(A="input", B="input", Y="output"),
                    parameters=dict(A_WIDTH="1"), attributes=dict(src="gate"),
                    connections=dict(A=[3], B=[4], Y=[5]))
        base = dict(ports=dict(a=dict(direction="input", bits=[3])), cells={"one": cell})
        other = deepcopy(base)
        other["cells"]["named"] = other["cells"].pop("one")
        other["cells"]["named"]["attributes"]["src"] = "view"
        self.assertEqual(view.same(base, other)["instances"], 1)
        for key, value in (("connections", dict(A=[4], B=[3], Y=[5])),
                           ("parameters", dict(A_WIDTH="10")), ("type", "$or")):
            wrong = deepcopy(other)
            wrong["cells"]["named"][key] = value
            with self.subTest(field=key), self.assertRaises(ValueError):
                view.same(base, wrong)
        extra = deepcopy(other)
        extra["cells"]["again"] = cell
        with self.assertRaises(ValueError):
            view.same(base, extra)
        other["ports"]["a"]["bits"][0] = 4
        with self.assertRaises(ValueError):
            view.same(base, other)

    def test_the_added_input_must_reach_all_four_machines(self):
        wires = {"phys": list(range(16)), "irq": list(range(16, 24)), "crc_ok": [24],
                 "crc_send_bit": [25], "match_q": [26], "line_on": [27], "match_b_q": [30]}
        old = list(range(28)) + ["0"]*4
        pins = old.copy()
        pins[30] = 30
        wires.update(pins=old, extended_pins=pins)
        for i in range(4):
            wires[f"g_sm[{i}].u_sm.pins"] = pins.copy()
        mod = dict(netnames={"u_core."+k: dict(bits=v) for k, v in wires.items()})
        self.assertEqual(view.check_bus(mod, True), pins)
        with self.assertRaises(ValueError):
            view.check_bus(mod, False)
        for k in range(4):
            wrong = deepcopy(mod)
            wrong["netnames"][f"u_core.g_sm[{k}].u_sm.pins"]["bits"][30] = "0"
            with self.assertRaises(ValueError):
                view.check_bus(wrong, True)

    def test_receipt_needs_both_kinds_of_storage(self):
        rec = json.loads((HERE / "candidate_a/proof-view.json").read_bytes())
        identity = json.loads((HERE / "candidate_a/identity.json").read_bytes())
        self.assertEqual(rec["src"], identity["src"])
        self.assertEqual(rec["tests"], view.REVISION)
        self.assertEqual(rec["core"], dict(period=198, machines=4, proofs=8, controls=32))
        self.assertEqual(rec["trace"], dict(falling_edges=640, variables=3456,
                                           unused=["acquire", "advance", "early", "late", "outside"]))
        self.assertEqual(set(rec["view"]), {"mimic_core.v", "mimic_mrx.v"})
        for name in ("flop", "latch"):
            self.assertGreater(rec[name]["instances"], 10000)
            self.assertRegex(rec[name]["circuit_sha256"], "^[a-f0-9]{64}$")
            self.assertEqual(rec[name]["pin_proofs"], ["zero", "one"])


if __name__ == "__main__":
    unittest.main()
