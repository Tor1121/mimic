"""Fast regression checks. Run with python -m unittest discover -s verif/mutation."""
import io
import json
import pathlib
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import mutate


def cli(*args, status=0):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(sys, "argv", ["mutate.py", *args]):
        with unittest.TestCase().assertRaises(SystemExit) as stop:
            mutate.main()
        assert stop.exception.code == status
    return out.getvalue()


class MutationTest(unittest.TestCase):
    def test_proof_arms(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(mutate, "SRC", pathlib.Path(tmp)):
            (mutate.SRC / "unit.v").write_text("""
`ifdef FORMAL_GATES
`ifdef OTHER
a = a + b;
`else
a = ~b;
`endif
`elsif FORMAL
a = a & b;
`else
a = a - b;
`endif
`ifndef FORMAL
a = a ^ b;
`else
a = ~b;
`endif
""")
            self.assertEqual([c[2] for c in mutate.candidates("unit.v")], ["+", "&"])

    def test_interrupted_shard(self):
        def interrupt(futures):
            yield futures[0]
            raise KeyboardInterrupt

        places = "mimic_cfg.v:52:22;mimic_seq.v:63:17;mimic_fifo.v:135:37"
        with tempfile.TemporaryDirectory() as tmp:
            path = str(pathlib.Path(tmp) / "results.json")
            with patch.object(mutate, "run", side_effect=mutate.TimedOut), \
                    patch("concurrent.futures.as_completed", interrupt), self.assertRaises(KeyboardInterrupt):
                cli("run", "--places", places, "--shard", "1/2", "--timeout", "17", "--out", path)
            data = json.loads(pathlib.Path(path).read_text())
            self.assertEqual((data["total"], data["planned"], len(data["results"])), (4, 2, 1))
            report = cli("report", path)
            self.assertIn("1 not reached", report)
            self.assertIn("timeout (compile, limit 17s)", report)
            self.assertIn("0 caught", report)
            self.assertIn("3 not reached", cli("report", "--all-shards", path))

    def test_legacy_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "old.json"
            path.write_text(json.dumps({"n": 2000, "shard": "1/12", "results": [
                {"where": "a", "result": "timeout"}, {"where": "b", "result": "chip"},
                {"where": "c", "result": "error: missing results"}]}))
            report = cli("report", str(path), status=1)
            self.assertIn("0 not reached", report)
            self.assertIn("1 caught (1 by chip)", report)
            self.assertIn("CHECK DID NOT RUN", report)

    @patch.object(mutate, "SBY", "/bin/sby")
    @patch.object(mutate, "failed", return_value=False)
    def test_gate_deadlines(self, _):
        for name, task in (("mimic_fifo.v", "gates"), ("mimic_sm.v", "scratch")):
            def run(cmd, cwd, env, timeout):
                if cmd[-1] == task:
                    raise mutate.TimedOut
                return 0, ""

            with patch.object(mutate, "run", run):
                result = mutate.check(mutate.all_candidates([name])[0], False, 20, 5000)
            self.assertEqual(result["result"], "timeout")
            self.assertEqual(result["stage"], "formal fifo.sby " + task)
            self.assertEqual(result["limit"], 1800)
            self.assertIn(result["stage"], result["seconds"])

    @patch.object(mutate, "YOSYS", "yosys")
    def test_loop_elaboration(self):
        mutant = next(m for m in mutate.all_candidates(["mimic_crc.v"]) if "137:35 " in m[4])
        with patch.object(mutate, "run", return_value=(1, "unroll limit of 4000 exhausted")):
            result = mutate.check(mutant, True, 20, 5000)
        self.assertEqual(result["result"], "invalid")
        self.assertEqual(result["stage"], "Yosys elaboration")
