"""A timed readout is valid only with a clean run and both detector controls."""
from pathlib import Path
import unittest
from tempfile import TemporaryDirectory

from startup.timed_saved import transcript, startup


class TimedReadout(unittest.TestCase):
    def test_reject_a_missing_reply_or_a_silent_probe(self):
        end = 100000 + 99822 * 20834 + 10417
        text = (f"AUDIT_DONE\nREADOUT 65 1 35 34\nREADOUT 64 1 34 34\nREADOUT 65 0 35 34\n"
                f"COMPLETE rises=99822 commands=243 samples=8920 replies=104 state=5534\n"
                f"DETECTED pin {end+100}\nDETECTED state {end+300}\nRECOVERED\n")
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "run.log"
            path.write_text(text)
            self.assertEqual(transcript(path, 8920), [end + 100, end + 300])
            for bad in (text.replace("104 ", "103 "), text.replace("65 0", "65 1"),
                        text.replace("pin", "state"), text.replace(str(end + 100), str(end + 101)),
                        text.replace("AUDIT_DONE", ""), text.replace("RECOVERED", ""),
                        text + "FATAL: unexpected X\n", text + "DETECTED pin 5\n", text + text):
                path.write_text(bad)
                with self.assertRaises(ValueError):
                    transcript(path, 8920)

    def test_reset_must_finish_before_observation_begins(self):
        pins = "00000000 00000000 00000000"
        text = (f"EARLY time=10416 bit=18 reset=x q=x\n"
                f"PROBE time=10416 resets=1 unknown=1 pins={pins}\n"
                f"PROBE time=110416 resets=0 unknown=0 pins={pins}\n"
                f"ARMED time=110416 pins=853 state=11777 reset=11772\n")
        expected = dict(late=1, unknown=1, early_bits=[18], pins_ps=853, state_ps=11777,
                        reset_ps=11772, initial_pins=pins, armed_pins=pins)
        self.assertEqual(startup(text.splitlines()), expected)
        for bad in (text.replace("853", "110417"), text.replace("110416 resets=0", "110416 resets=1"),
                    text.replace("unknown=0", "unknown=1"), text.replace("bit=18", "bit=5534"),
                    text.replace("0 00000000\nARMED", "0 0z000000\nARMED"),
                    text.replace("EARLY", "ABSENT"), text.replace("PROBE", "MISSING"),
                    text.replace("ARMED", "UNARMED"), text + text):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                startup(bad.splitlines())


if __name__ == "__main__":
    unittest.main()
