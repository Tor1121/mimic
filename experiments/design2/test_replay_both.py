"""Require the two simulators to accept every clock from one recording."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from prepare import HERE


@unittest.skipUnless(sys.platform == "linux", "The two replay processes share a Linux memory file")
class ReplayBoth(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.runner = root / "both"
        self.chips = [root / name for name in ("frozen", "candidate")]
        subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2",
                        HERE / "combined/replay_both.c", "-o", self.runner], check=True)
        self.data = bytes(range(256)) * 512
        self.want = b"8192 clocks identical\n"
        expected = root / "expected"
        expected.write_bytes(self.data)
        for chip in self.chips:
            self.stub(chip, 'cmp - "$(dirname "$0")/expected" || exit 1\necho 8192 clocks identical')

    @staticmethod
    def stub(path, body):
        path.write_text("#!/bin/sh\n" + body + "\n")
        path.chmod(0o700)

    def check(self, ok, data=None):
        env = dict(os.environ, FROZEN_SIM=str(self.chips[0]), CANDIDATE_SIM=str(self.chips[1]))
        run = subprocess.run([self.runner], input=self.data if data is None else data,
                             env=env, capture_output=True, timeout=10)
        self.assertEqual(run.returncode == 0, ok, (run.stderr, run.stdout))
        self.assertEqual(run.stdout == self.want, ok)
        return run.stdout

    def test_both_start_at_the_first_byte_and_see_the_same_long_stream(self):
        self.check(True)
        self.check(False, self.data[:-1])
        self.check(False, self.data[:-16])

    def test_each_simulator_can_lose_the_test(self):
        for chip in self.chips:
            original = chip.read_text()
            self.stub(chip, 'echo "clock 7 differs"\nexit 1')
            verdict = self.check(False)
            self.assertIn(b"clock 7 differs", verdict)
            self.assertIn(chip.name.encode(), verdict)
            chip.write_text(original)

    def test_no_credit_for_an_incomplete_or_ambiguous_run(self):
        for body in ("echo 8192 clocks identical", "cat >/dev/null\necho 8191 clocks identical",
                     "cat >/dev/null\necho 8192 clocks identical\nexit 1",
                     "cat >/dev/null\necho 8192 clocks identical\necho warning", "kill -TERM $$"):
            with self.subTest(body=body):
                self.stub(self.chips[1], body)
                self.check(False)

    def test_two_names_for_one_chip_do_not_count(self):
        self.chips[1] = self.runner.with_name("alias")
        self.chips[1].symlink_to(self.chips[0])
        self.check(False)


if __name__ == "__main__":
    unittest.main()
