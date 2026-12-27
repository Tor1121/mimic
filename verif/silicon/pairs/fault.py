"""Find a scored witness to one extra tick for each kind of step."""
from steps import lock, describe
from check import Bus, load
import sys
from pathlib import Path


def categories(step):
    op, arg, cond, count, levels, flags = step.split("/")
    yield op
    if arg.startswith("exec"):
        yield op+"-exec"
    if op == "in" and "P" in flags:
        yield "autopush"
    if op == "out" and "R" in flags and "S" not in flags:
        yield "refill"
    for flag, name in zip("XEWSD", ("side", "child", "wrap", "stall", "delayed")):
        if flag in flags:
            yield name


def test(key, where, expected):
    class Extra(lock.Mimic):
        at = 0

        def _eval(self, s, f, pins, irq, tick, enabled):
            e = super()._eval(s, f, pins, irq, tick, enabled)
            if tick and enabled and not s.index and not s.forced:
                if self.at == where:
                    assert describe(self, s, f, e) == expected
                    e.nxt["delay"] = e.nxt.get("delay", s.delay) + 1
                self.at += 1
            return e

    return load(Bus("fault", None, Extra))["trial"](key)


def main(rows):
    found = {}
    need = set()
    for row in rows:
        key, *parts = row.split()
        for t, step in enumerate(parts[4:]):
            cats = set(categories(step))
            need.update(cats)
            # Skip a permanent halt, where a delay cannot move the PC.
            if len(set(parts[0][t:])) == 1:
                continue
            if not cats.difference(found):
                continue
            got = test(int(key), t, step)
            if got.split()[0] != parts[0]:
                for name in sorted(cats.difference(found)):
                    found[name] = (key, t+1, parts[0], got.split()[0])
    for name in sorted(found):
        print(name, *found[name])
    assert found.keys() == need, need.difference(found)


if __name__ == "__main__":
    main(Path(sys.argv[1]).read_text().splitlines())
