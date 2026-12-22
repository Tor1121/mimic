"""Reject wrong pins, a missed reset value or SPI traffic sent before the frame."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from candidate_a import switch_records as records


class LiveReceive(unittest.TestCase):
    def setUp(self):
        self.base = dict(
            clocks=104848, commands_sha256="d"*64, packets=[[65, False], [65, True], [64, True]],
            readback=[0, 2, 2, 2, 2, 0, 1, 1, 1, 1, 0, 2, 2, 2, 2, 0], transfers=268,
            injected_x=["pin", "state"], state=60, nl="rtl")

    def test_pin_checks_need_the_same_commands_and_correct_netlist(self):
        gate = dict(self.base, nl="a"*64, state=5534)
        records.verify(self.base, "rtl", "d"*64)
        records.verify(gate, "a"*64, "d"*64)
        for key, other in (
                ("readback", [0]*16), ("clocks", 109686), ("commands_sha256", "e"*64),
                ("nl", "b"*64), ("packets", [[65, False], [65, False], [64, True]]),
                ("state", 5533), ("transfers", 267), ("injected_x", ["pin"])):
            with self.subTest(field=key), self.assertRaises(ValueError):
                records.verify(dict(gate, **{key: other}), "a"*64, "d"*64)

    def test_both_replays_have_to_finish(self):
        text = ("p/check_mid_frame.py::test_changes_during_the_payload\t1\t88496\tidentical\n"
                "p/check_saved_switch.py::test_recover_with_the_saved_bit\t1\t92528\tidentical\n")
        log = ("replayed on the Verilog: 2 tests, 2 chips, 181024 clocks\n"
               "2 passed in 1.01s\n")
        with TemporaryDirectory() as d:
            path = Path(d) / "result"
            path.with_suffix(".log").write_text(log)
            path.with_suffix(".tsv").write_text(text)
            self.assertEqual(records.replays(path)["clocks"], 181024)
            for bad in [text.replace("88496", "88497"), text.replace("identical", "timeout"),
                        text.splitlines()[0], text.replace("mid_frame", "saved_switch"),
                        text.replace("88496", "88495").replace("92528", "92529")]:
                path.with_suffix(".tsv").write_text(bad)
                with self.assertRaises(ValueError):
                    records.replays(path)


if __name__ == "__main__":
    unittest.main()
