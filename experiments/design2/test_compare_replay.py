"""A matching clock total cannot hide a skipped test or an earlier exit."""
from pathlib import Path
import tempfile
import unittest

from compare_replay import compare, load, summary


class Comparison(unittest.TestCase):
    def test_same_old_tests_plus_the_new_module(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "log.tsv"
            part = "tests/test_spi.py::frame\t2\t123\tidentical\n"
            other = "tests/test_usb.py::packet\t1\t90\tidentical\n"
            added = "tests/test_dual_crc.py::tx\t1\t48\tidentical\n"

            def rows(text):
                log.write_text(text)
                return load(log)

            old = rows(part + other)
            self.assertEqual(summary(old), summary(rows(other + part)))
            self.assertEqual(compare(old, rows(other + added + part), "dual_crc"), summary(rows(added)))
            for text in (other + added, part + other + part + added, part + other,
                         part.replace("123", "122") + other.replace("90", "91") + added,
                         part + other + added.replace("identical", "different")):
                with self.subTest(text=text), self.assertRaises(ValueError):
                    compare(old, rows(text), "dual_crc")
            with self.assertRaises(ValueError):
                compare(old, rows(other + added + part))


if __name__ == "__main__":
    unittest.main()
