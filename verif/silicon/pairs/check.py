"""Run the board kernel through the third experiment's bus and clock comparator."""
import sys
import types
from unittest.mock import patch

from steps import HERE, lock, observer
import refill_rules


class Bus(lock.Bus):
    def settle(self, us):
        # All paths have reached a permanent stall or self-loop in 32 clocks.
        for _ in range(32):
            self.tick()


def load(regs):
    fake = types.SimpleNamespace(mem32=regs, freq=lambda: 125000000, disable_irq=lambda: 0,
                                 enable_irq=lambda key: None)
    env = {}
    with patch.dict(sys.modules, machine=fake), patch("time.sleep_us", getattr(regs, "settle", None), create=True):
        exec((HERE/"board.py").read_text(), env)
    return env


def check(name, library):
    model = lock.Mimic
    pairs = set()
    if name == "model":
        model = observer(model, pairs, True)
    else:
        assert not library
        model = refill_rules.changed(model, refill_rules.RULES[name])
    regs = Bus("step-pairs", library, model)
    env = load(regs)
    with open(name+".rows", "w") as out:
        for k in range(env["COUNT"]):
            regs.current = k
            if name == "model":
                regs.chip.trace.clear()
            result = env["trial"](k)
            if name == "model":
                trace = regs.chip.trace[:env["TICKS"]]
                assert len(trace) == env["TICKS"]
                assert result == env["trial"](k), k
                print(k, result, *trace, file=out)
            else:
                print(k, result, file=out)
            if not k % 500:
                print(name, k, regs.clocks, flush=True)
    print(name, regs.clocks, "clocks", len(pairs), "pairs", flush=True)
    if name == "model":
        with open("reachable.tsv", "w") as out:
            for pair in sorted(pairs):
                print(*pair, sep="\t", file=out)


if __name__ == "__main__":
    check(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
