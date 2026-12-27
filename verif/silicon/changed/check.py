"""Replay the actual MicroPython trial, using third_check's Verilator bridge."""
import argparse
import sys
import types
from unittest.mock import patch
from concurrent.futures import ProcessPoolExecutor

from cases import HERE, Path, generate

sys.path.insert(0, str(HERE.parent))
import third_check as lock
import third_faults


class Bus(lock.Bus):
    def settle(self, us):
        # Joined sampler stalls once all 128 samples have been taken.
        for _ in range(140):
            self.tick()


def replay(args, model=lock.Mimic):
    name, cases, library = args
    if name != "model":
        with patch.dict(third_faults.FAULTS, refill=("and not out_past and", "and")):
            model = third_faults.mutant(name)
    bus = Bus(name, library, model)
    fake = types.SimpleNamespace(mem32=bus, freq=lambda: 125000000,
                                 disable_irq=lambda: 0, enable_irq=lambda key: None)
    env = {}
    with patch.dict(sys.modules, machine=fake), patch("time.sleep_us", bus.settle, create=True):
        exec((HERE/"board.py").read_text(), env)
    traces = []
    for k, (label, c) in enumerate(cases):
        bus.current = k, label
        trace = env["trial"](c)
        if library:
            assert trace == env["trial"](c), bus.current
        traces.append(trace)
        if k % 500 == 0:
            print(name, k, bus.clocks, flush=True)
    print(name, bus.clocks, "clocks", flush=True)
    return traces


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cache", type=Path)
    ap.add_argument("library")
    ap.add_argument("--freeze", action="store_true")
    args = ap.parse_args()
    cases = generate(args.cache)
    names = ["model", *third_faults.FAULTS, "refill"]
    with ProcessPoolExecutor(4) as pool:
        results = pool.map(replay, [(n, cases, args.library if n == "model" else None) for n in names])
        normal = next(results)
        from changed import predictions
        data = predictions(cases, normal)
        if args.freeze:
            with (HERE/"expected.tsv").open("x", encoding="ascii", newline="\n") as out:
                out.write(data)
        else:
            assert data == (HERE/"expected.tsv").read_text()
        for name, traces in zip(names[1:], results):
            bad = [k for k, trace in enumerate(traces) if trace != normal[k]]
            assert bad, name
            print(name, len(bad), "first", bad[0], cases[bad[0]][0])
