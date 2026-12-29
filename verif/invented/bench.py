"""The trusted side: sends the hidden requests to a candidate and judges the capture.

    python3 bench.py BUNDLE ID SEED CANDIDATE.py [--mode vary|min|max] [--phase NS] [--trace FILE]

BUNDLE is the hidden zip or its directory. It is imported as delivered and
judged by its own `check`. The candidate runs in a process of its own and
gets nothing but wire changes. Exit status 0 pass, 1 fail, 2 bench error.
"""
import argparse
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
LIMIT = 100_000_000         # the chip asks to be woken on every clock


class Child:
    def __init__(self, candidate, phase, wires, stderr=None):
        self.wires = set(wires)
        root = HERE.parents[1]
        env = {"PATH": os.environ["PATH"], "PYTHONPATH": os.pathsep.join([str(root / "sw"), str(root / "verif/replay")])}
        if os.environ.get("INVENTED_VERILOG"):
            env["INVENTED_VERILOG"] = "1"
        self.process = subprocess.Popen(
            [sys.executable, "-B", str(HERE / "chip.py"), str(candidate), str(phase)], text=True,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=stderr, env=env)

    def step(self, now, changes, wake):
        self.process.stdin.write(json.dumps([now, changes, wake], separators=(",", ":")) + "\n")
        self.process.stdin.flush()
        line = self.process.stdout.readline()
        if not line:
            raise RuntimeError("the candidate stopped")
        drive, alarm = json.loads(line)
        if set(drive) - self.wires:
            raise RuntimeError("the candidate drives a wire the protocol does not have")
        return drive, alarm

    def close(self):
        self.process.stdin.close()
        self.process.stdout.close()
        try:
            return self.process.wait(60)
        except subprocess.TimeoutExpired:
            self.process.kill()
            raise RuntimeError("the candidate does not stop")


def trial(bundle, number, seed, candidate, mode="vary", phase=0, stderr=None):
    """(None or the reason for the failure, trace, end). One bundle per process."""
    if str(bundle) not in sys.path:
        sys.path.insert(0, str(bundle))
    from engine import specs
    import link
    importlib.import_module("batch%d" % ((number - 1) // 10 + 1))
    spec = specs[number]
    requester = link.Requester(spec, seed, mode)
    child = Child(candidate, phase, spec.wires, stderr)
    trace, end = [], 0
    try:
        trace, end = link.run(spec, requester, child, LIMIT)
        if child.close():
            raise RuntimeError("the candidate ended with an error")
        answers = link.check(spec, trace, end)
    except link.Failure as error:
        return str(error), trace, end
    finally:
        if child.process.poll() is None:
            child.process.kill()
    expected = [y for _, _, y in requester.cases]
    if len(expected) != 40 or expected.count(None) != 12:
        raise RuntimeError("not the agreed 40 requests")
    return (None if answers == expected else "answers differ"), trace, end


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("bundle", type=lambda p: Path(p).resolve(strict=True))
    parser.add_argument("number", type=int)
    parser.add_argument("seed", type=int)
    parser.add_argument("candidate", type=lambda p: Path(p).resolve(strict=True))
    parser.add_argument("--mode", choices=("vary", "min", "max"), default="vary")
    parser.add_argument("--phase", type=int, default=0)
    parser.add_argument("--trace", type=Path)
    a = parser.parse_args()
    reason, trace, end = trial(a.bundle, a.number, a.seed, a.candidate, a.mode, a.phase)
    if a.trace:
        a.trace.write_text(json.dumps({"trace": trace, "end_ns": end}))
    print("FAIL" if reason else "PASS", a.number, a.seed, a.mode, reason or "40 requests, %d events" % len(trace))
    return int(bool(reason))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        print("ERROR", error, file=sys.stderr)
        sys.exit(2)
