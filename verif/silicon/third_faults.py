"""Negative controls only. No mutant is used for prediction or hardware comparison."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from unittest.mock import patch
import sys
import types

import random_third as third
from third_check import Bus, IDS, first

FAULTS = {
    "irq": ("if self.measured and sm.phase and not irq & (1 << sm.wait_index):", "if False:"),
    "exec": ("(exec_new is not None and not self.measured) or skip", "exec_new is not None or skip"),
    "divider": ("sm.div_late if self.measured else total >> 8", "total >> 8"),
    "input": ("self.pins_now = pins & ~0xFFFF | sampled", "self.pins_now = pins"),
}


def mutant(name):
    source = (first.SW / "mimic/model.py").read_text()
    old, new = FAULTS[name]
    assert source.count(old) == 1
    namespace = dict(__package__="mimic", __name__="mimic.model")
    exec(compile(source.replace(old, new), name, "exec"), namespace)
    return namespace["Mimic"]


def exercise(name, ids=IDS):
    # Run one reading per deterministic case. Keep only the fault counts
    # and first witnesses once compared with the frozen, unmodified result.
    regs = Bus(3, None, mutant(name))
    env = {"__name__": "offline"}
    fake = types.SimpleNamespace(mem32=regs, freq=lambda: 125000000)
    with patch.dict(sys.modules, machine=fake), patch("time.sleep_us", regs.settle, create=True):
        exec(third.script(), env)
    rows = {}
    for k in ids:
        if Path("third-mismatch.txt").exists():
            raise RuntimeError("see third-mismatch.txt")
        rows[k] = env["one"](env["case"](k))
    return rows


def report(results):
    want = third.expected()
    for name, rows in zip(FAULTS, results):
        assert rows[-1] == want[-1]
        bad = [k for k in IDS if rows[k] != want[k]]
        assert bad
        print(name, len(bad), "of 2048, first", bad[0], flush=True)


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as pool:
        report(pool.map(exercise, FAULTS))
