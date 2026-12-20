"""Find how fast a program can read bits in tracking mode, with no assumption on the line."""
from collections import deque
from functools import lru_cache
from itertools import product
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from mimic import model
from mimic.model import mrx_sample
from edge_bounds import encode


INITIAL = (0, 0, 0, 0, 0, 0), False


def advance(item, first, second, take):
    state, valid = item
    middle, a, _ = mrx_sample(state, first, 2)
    end, b, _ = mrx_sample(middle, second, 2)
    bit = next((x[1] for x in (a, b) if isinstance(x, tuple)), None)
    fresh = "start" in (a, b)
    return (end, bit is not None or (valid and not take and not fresh)), bit


@lru_cache(None)
def edges(item):
    # A read of an empty decoder has no effect.
    choices = product((0, 1), (0, 1), range(1 + item[1]))
    return [(advance(item, a, b, take)[0], a * 4 + b * 2 + take) for a, b, take in choices]


def explore(charge):
    """At each state it is enough to keep the largest balance that reaches it."""
    best = {INITIAL: (0, b"")}
    work = deque([INITIAL])
    peak = 101
    while work:
        state = work.popleft()
        debt, path = best[state]
        for future, choice in edges(state):
            after = max(0, debt + charge * (choice & 1) - 10)
            if after > best.get(future, (-1,))[0]:
                new = path + bytes([choice])
                if charge == 48 and after > peak:
                    # A larger charge can exceed the proved limit. Keep
                    # extending the path until it has a repeatable cycle.
                    peak = after
                    if repeating(new) is not None:
                        return new
                best[future] = after, new
                work.append(future)
    maximum, witness = max(best.values())
    assert charge == 47 and maximum == 101 and len(best) == 6303
    return witness


def repeating(path):
    """Find a stretch with ten reads, returning to the same decoder state."""
    seen = {}
    item, reads = INITIAL, 0
    for clk, choice in enumerate(path):
        for was, count in seen.get(item, ()):
            if (clk - was, reads - count) == (47, 10):
                return path[:was], path[was:clk]
        seen.setdefault(item, []).append((clk, reads))
        reads += choice & 1
        item, _ = advance(item, choice >> 2, (choice >> 1) & 1, choice & 1)
    return None


def vectors(path):
    """Allow two initial clocks for the register fed by the falling edge."""
    item, value, debt, maximum, since, used = INITIAL, 0, 0, 0, 0, 0
    rows = []
    path = bytes(2) + path
    for i, choice in enumerate(path):
        first, second, take = choice >> 2, (choice >> 1) & 1, choice & 1
        assert not take or item[1]
        item, bit = advance(item, first, second, take)
        if bit is not None:
            value = bit
        mid = (path[i + 2] >> 1) & 1 if i + 2 < len(path) else 0
        inputs = first * 8 + second * 4 + mid * 2 + take
        state, valid = item
        result = 4 * encode(state) + 2 * valid + value
        rows.append(f"{inputs:x}{result:04x}\n")
        debt = max(0, debt + 47 * take - 10)
        used += take
        if debt == 0:
            since, used = i + 1, 0
        if debt > maximum:
            maximum = debt
            span = (used, i + 1 - since)
    return rows, maximum, span


def check(work, path, start=0, period=0):
    rows, maximum, span = vectors(path)
    assert maximum <= 101
    if not period:
        assert (maximum, span) == (101, (3, 4))
    else:
        assert period == 47 and start + period < len(path) - 2
        assert path[start:start+period] == path[start+period:start+2*period]
    (work / "samples.txt").write_text("".join(rows))
    subprocess.run(["vvp", "sim", f"+COUNT={len(rows)}", f"+START={start + 2}", f"+PERIOD={period}"],
                   cwd=work, check=True)
    print(f"Maximum balance {maximum}, {span[0]} bits in {span[1]} clocks")


def main():
    peak = explore(47)
    warm, loop = repeating(explore(48))
    src = Path(model.__file__).resolve().parents[2] / "src/mimic_mrx.v"
    test = Path(__file__).with_name("samples.v").resolve()
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        subprocess.run(["iverilog", "-g2012", "-s", "samples", "-o", "sim", src, test], cwd=work, check=True)
        check(work, peak)
        # Start checking the cycle after one repetition so the register
        # holding the last bit and both half-clock samples are settled.
        check(work, warm + 4 * loop, len(warm) + len(loop), len(loop))


if __name__ == "__main__":
    main()
