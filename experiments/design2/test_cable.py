"""The bench trace and the tested chip must name the same source files."""
import unittest

from candidate_a import cable


class Cable(unittest.TestCase):
    def test_all_the_file_entries_in_the_log_are_required(self):
        files = {f"mimic/file{k}.py": f"{k:016x}" for k in range(13)}
        lines = [f"sha256 {digest} {name}" for name, digest in files.items()]
        self.assertEqual(cable.fingerprints("\n".join(lines)), files)
        for bad in ([], lines[:12], lines+[lines[0]], lines[:12]+[lines[0]],
                    lines[:12]+["sha256 0 mimic/file12.py"],
                    lines[:12]+["sha256 000000000000000c ../file12.py"]):
            with self.subTest(entries=len(bad)), self.assertRaises(ValueError):
                cable.fingerprints("\n".join(bad))

    def test_check_both_forms_of_the_file(self):
        raw = b"hello\n"
        f = cable.check_blob("board48.py", raw, "cd2eca3535741f27")
        self.assertEqual(f["length"], 6)
        for blob in (b"HELLO\n", raw+b"\n", b"hello\r\n", b"hello"):
            with self.subTest(blob=blob), self.assertRaises(ValueError):
                cable.check_blob("board48.py", blob, "cd2eca3535741f27")

    def test_source_identity_and_files_on_the_cable(self):
        receipt = cable.read()
        self.assertEqual(receipt["src"], cable.spec()["src"])
        self.assertEqual(len(receipt["files"]), 13)
        self.assertEqual(cable.counts(cable.record()), [(5, 5, 0), (300, 300, 0)])
        cable.verify(receipt)
        altered = dict(receipt, src="0"*40)
        with self.assertRaises(ValueError):
            cable.verify(altered)
        one = next(iter(receipt["files"].values()))
        one["printed"] = "0"*16
        with self.assertRaises(ValueError):
            cable.verify(receipt)


if __name__ == "__main__":
    unittest.main()
