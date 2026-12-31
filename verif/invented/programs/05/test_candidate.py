"""My own test of candidate.py. The requester, the judge and every kind of damage are written from the sheet.

    MIMIC=/path/to/mimic python3 test_candidate.py                      everything, phase 0
    MIMIC=/path/to/mimic python3 test_candidate.py forty --seed 3 --mode min --phase 7
    MIMIC=/path/to/mimic python3 -m pytest test_candidate.py

Tests: example, forty, damage, limits, glitch, long, rearm. MIMIC is the unpacked repository. Without it the test looks
in the directories above this file and above the current one. INVENTED_VERILOG=1 runs the chip's Verilog as well.
Only the wires are judged.
"""
import argparse
import os
from pathlib import Path
import random
import re
import sys

HERE = Path(__file__).resolve().parent
ROOTS = [Path(os.environ["MIMIC"])] if "MIMIC" in os.environ else \
    [d / s for base in (HERE, Path.cwd()) for d in (base, *base.parents) for s in ("", "mimic", "repo/mimic")]
ROOT = next((r.resolve() for r in ROOTS if (r / "verif/invented/play.py").exists()), None)
if ROOT is None:
    sys.exit("set MIMIC to the unpacked repository")
sys.path.insert(0, str(ROOT / "verif/invented"))
from play import play  # noqa: E402

WIRES, IDLE = "AB", 50_000
shortest, longest = (lambda a, b: a), (lambda a, b: b)

EXAMPLE = """
50000/A 58800/- 59900/A 61000/AB 62100/- 64300/A 65400/B 66500/- 68700/A 69800/AB 70900/- 73100/A 74200/B 75300/-
77500/A 78600/AB 79700/- 81900/A 83000/AB 84100/- 86300/A 87400/B 88500/- 90700/A 91800/B 92900/- 95100/A 96200/B
97300/- 99500/A 100600/B 101700/- 103900/A 105000/B 106100/- 108300/A 109400/B 110500/- 112700/A 113800/B 114900/-
117100/A 118200/B 119300/- 121500/A 122600/B 123700/- 125900/A 127000/B 128100/- 130300/A 131400/B 132500/-
134700/A 135800/AB 136900/- 139100/A 140200/B 141300/- 143500/A 144600/AB 145700/- 147900/A 149000/B 150100/-
152300/A 153400/B 154500/- 156700/A 157800/AB 158900/- 161100/A 162200/AB 163300/- 165500/B 178700/-"""


# ---- the sheet ------------------------------------------------------------------------------------
def coded(x):
    r = (len(x) + 1) // 2
    return x[:r] + [sum(a ^ j for j, a in enumerate(x)) % 256] + x[r:]


def frame(data, answer, pick, bits=None):
    """Coded bytes as runs [mask, ns]. `bits` cuts the body."""
    def k(n):
        return pick(1100 * n, 1100 * n + 300)
    runs = [[1, k(9 if answer else 8)], [0, k(1)]]
    for v in [b >> i & 1 for b in data for i in range(8)][:bits]:
        runs += [[1, k(1)], [2 + v, k(1)], [0, k(2)]]
    return runs + [[2, k(12)]]


def decode(runs, answer):
    """The payload of a perfect frame, or None."""
    def is_run(run, mask, k):
        return run[0] == mask and 1100 * k <= run[1] <= 1100 * k + 300
    body = runs[2:-1]
    if len(runs) < 3 or len(body) % 24 or not is_run(runs[0], 1, 9 if answer else 8) \
            or not is_run(runs[1], 0, 1) or not is_run(runs[-1], 2, 12):
        return None
    bits = []
    for a, b, c in zip(body[::3], body[1::3], body[2::3]):
        if not is_run(a, 1, 1) or not (is_run(b, 2, 1) or is_run(b, 3, 1)) or not is_run(c, 0, 2):
            return None
        bits.append(b[0] - 2)
    data = [sum(v << j for j, v in enumerate(bits[i:i + 8])) for i in range(0, len(bits), 8)]
    if not 2 <= len(data) <= 33:
        return None
    x = data[:len(data) // 2] + data[len(data) // 2 + 1:]
    return x if coded(x) == data else None


def expected(runs):
    x = decode(runs, False)
    return None if x is None else x[1:] + x[:1]


# ---- the requester and the judge ------------------------------------------------------------------
class Requester:
    """Sends each case (name, runs, idle): the runs, `idle` ns after the last edge on any wire."""

    def __init__(self, cases):
        self.cases, self.sent, self.queue, self.low, self.mine = cases, [], [], 0, 0
        self.next = cases[0][2]

    def step(self, now, changes, wake):
        drive = {}
        for wire, level in changes.items():
            bit = 1 << WIRES.index(wire)
            self.low = self.low & ~bit if level else self.low | bit
        if wake and now == self.next:
            if not self.queue:
                t = now
                for mask, ns in self.cases[len(self.sent)][1]:
                    if not self.queue or mask != self.queue[-1][1]:
                        self.queue.append((t, mask))
                    t += ns
                self.queue.append((t, 0))
                self.sent.append(list(self.queue))
            _, mask = self.queue.pop(0)
            drive = {w: 0 if mask >> i & 1 else None for i, w in enumerate(WIRES) if (mask ^ self.mine) >> i & 1}
            self.mine = mask
            self.next = self.queue[0][0] if self.queue else None
        if changes and not self.queue:
            more = not self.low and len(self.sent) < len(self.cases)
            self.next = now + self.cases[len(self.sent)][2] if more else None
        return drive, self.next


def judge(cases, sent, trace):
    """The faults of a capture, and the answers' delays."""
    faults, delays, low, last, masks = [], [], 0, {}, []
    for t, changes in trace:
        for wire, level in changes.items():
            if t - last.get(wire, -250) < 250:
                faults.append("two edges of %s within 250 ns at %d" % (wire, t))
            last[wire] = t
            bit = 1 << WIRES.index(wire)
            low = low & ~bit if level else low | bit
        masks.append((t, low))
    if len(sent) != len(cases):
        faults.append("only %d of %d requests were sent" % (len(sent), len(cases)))
    for i, ((name, runs, _), edges) in enumerate(zip(cases, sent)):
        stop = sent[i + 1][0][0] if i + 1 < len(sent) else 1 << 62
        here = [m for m in masks if edges[0][0] <= m[0] < stop]
        end, reply = edges[-1][0], here[len(edges):]
        want, wrong = expected(runs), None
        if here[:len(edges)] != edges:
            wrong = "the wires changed during the request"
        elif want is None:
            wrong = "an answer, not silence" if reply else None
        elif not reply:
            wrong = "no answer"
        else:
            delays.append(reply[0][0] - end)
            got = decode([[m, after[0] - t] for (t, m), after in zip(reply, reply[1:])], True)
            if not 12_000 <= delays[-1] <= 30_000:
                wrong = "answer after %d ns" % delays[-1]
            elif reply[-1][1] or got != want:
                wrong = "the answer is %s, not %s" % (got, want)
        if wrong:
            faults.append("request %d (%s): %s" % (i, name, wrong))
    return faults, delays


# ---- what is sent ---------------------------------------------------------------------------------
def payload(rnd, n):
    return [rnd.randrange(256) for _ in range(n)]


def good(rnd, n=None, pick=None, idle=IDLE):
    n = n or rnd.choice((1, 1, 2, 3))
    return "good, %d bytes" % n, frame(coded(payload(rnd, n)), False, pick or rnd.choice((shortest, longest, rnd.randint))), idle


def damaged(rnd):
    """(name, runs) for every kind of damage I could think of."""
    def base(n=None):
        return frame(coded(payload(rnd, n or rnd.randint(1, 2))), False, rnd.randint)

    def change(name, i, ns=None, mask=None):
        runs = base()
        runs[i] = [runs[i][0] if mask is None else mask, runs[i][1] if ns is None else ns]
        return name, runs
    for name, i, k in (("leader", 0, 8), ("pause after the leader", 1, 1), ("first A", 2, 1), ("first B", 3, 1), ("first idle", 4, 2),
                       ("last A", -4, 1), ("last B", -3, 1), ("last idle", -2, 2), ("seal", -1, 12)):
        lo, hi = 1100 * k, 1100 * k + 300
        yield change(name + " 100 ns short", i, lo - 100)
        yield change(name + " 100 ns long", i, hi + 100)
        yield change(name + " short", i, rnd.randint(300, lo - 100))
        yield change(name + " long", i, hi + 100 + rnd.randint(0, 1500))
    yield change("leader of an answer", 0, 9900)
    yield change("leader 11000", 0, 11000)
    yield change("idle of 1 unit", 4, 1200)
    yield change("B of 2 units", 3, 2300)
    yield change("A of 2 units", 2, 2300)
    yield change("pause of 2 units", 1, 2300)
    for i, masks in ((0, (2, 3)), (2, (3,)), (-1, (1, 3))):
        for mask in masks:
            yield change("run %d with mask %d" % (i, mask), i, mask=mask)
    for _ in range(4):
        runs = base(rnd.randint(1, 4))
        runs[rnd.randrange(3, len(runs) - 1, 3)][0] ^= 1
        yield "one bit wrong", runs
    data = coded(payload(rnd, 3))
    data[2] ^= 1 << rnd.randrange(8)
    yield "wrong check", frame(data, False, rnd.randint)
    for bits in (0, 1, 7, 8, 9, 15, 17, 23):
        yield "%d bits" % bits, frame([0, 0, 0], False, rnd.randint, bits)
    for _ in range(8):                          # breaks off, from a wire that is low
        runs = base()
        runs = runs[:rnd.randrange(1, len(runs))]
        while not runs[-1][0]:
            runs.pop()
        yield "breaks off after %d runs" % len(runs), runs
    for i, name in ((0, "leader"), (2, "A"), (3, "B"), (-1, "seal")):
        for wire in (1, 2):                     # one wire changes for 250 ns
            runs = base()
            i %= len(runs)
            mask, ns = runs[i]
            t = rnd.randint(250, ns - 500)
            runs[i:i + 1] = [[mask, t], [mask ^ wire, 250], [mask, ns - t - 250]]
            yield "%s, a glitch on %s" % (name, WIRES[wire - 1]), runs
    runs = frame(coded([255, 255]), False, rnd.randint)
    for rest in (1, 2):                         # two wires that should change together do not
        yield "AB ends with %s alone" % WIRES[rest - 1], runs[:3] + [[3, 1150], [rest, 200]] + runs[4:]
    yield "the seal ends with A", runs[:-1] + [[2, 13_220], [3, 250]]
    yield "idle ends with B", runs[:4] + [[0, 2200], [2, 250]] + runs[5:]
    yield "idle between A and B", frame([0, 0], False, rnd.randint)[:2] + [[1, 1150], [0, 250]] + frame([0, 0], False, rnd.randint)[3:]


def cases_example(seed, mode):
    points = [(int(t), sum(1 << WIRES.index(w) for w in m if w != "-")) for t, m in re.findall(r"(\d+)/(\S+)", EXAMPLE)]
    runs = [[m, after[0] - t] for (t, m), after in zip(points, points[1:])]
    assert runs == frame([0x35, 0x00, 0xCA], False, shortest) and expected(runs) == [0xCA, 0x35]
    return [("the sheet's example", runs, points[0][0])]


def cases_forty(seed, mode):
    """Forty requests in a row, like the final test: all lengths up to 32, twelve of them damaged."""
    rnd = random.Random(seed)
    pick = {"vary": rnd.randint, "min": shortest, "max": longest}[mode]
    lengths = [1, 2, 32, 31, 3, 4, 8, 16, 17, 15, 1, 5, 32] + [rnd.randint(1, 7) for _ in range(27)]
    spoil = dict(zip(rnd.sample(range(1, 40), 12), ["check", "leader", "short", "timing"] * 3))
    rnd.shuffle(lengths)
    cases = []
    for i, n in enumerate(lengths):
        kind, data = spoil.get(i, "good"), coded(payload(rnd, n))
        if kind == "check":
            data[(n + 1) // 2] ^= 1 << rnd.randrange(8)
        runs = frame(data, False, pick)
        if kind == "leader":
            runs[0][1] = rnd.choice((9200, 9900, 10_200, 11_300))
        elif kind == "timing":
            j = rnd.randrange(1, len(runs) - 1)
            runs[j][1] = rnd.choice((1000, 1700) if runs[j][0] or j == 1 else (1700, 2100, 2600))
        elif kind == "short":
            runs = runs[:max(3, len(runs) // 2)]
            while not runs[-1][0]:
                runs.pop()
        cases.append((kind + ", %d bytes" % n, runs, IDLE))
    return cases


def cases_damage(seed, mode):
    """Every kind of damage, each followed by a good message."""
    rnd = random.Random(seed)
    cases = [good(rnd)]
    for name, runs in damaged(rnd):
        cases.append((name, runs, IDLE + rnd.choice((0, 0, rnd.randrange(3000)))))
        cases.append(("after: " + name, *good(rnd)[1:]))
    return cases


def cases_limits(seed, mode):
    """Every run at its exact limits and 100 ns outside, all others random."""
    rnd = random.Random(seed)
    cases = []
    for i, k in ((0, 8), (1, 1), (2, 1), (3, 1), (4, 2), (6, 1), (-4, 1), (-3, 1), (-2, 2), (-1, 12)):
        for ns in (1100 * k - 100, 1100 * k, 1100 * k + 300, 1100 * k + 400):
            runs = frame(coded(payload(rnd, 1)), False, rnd.randint)
            runs[i][1] = ns
            cases.append(("run %d of %d ns" % (i, ns), runs, IDLE + rnd.randrange(100)))
    return cases


def cases_glitch(seed, mode):
    """A wire that changes for 250 ns, tried at many moments of a run whose total is legal."""
    rnd = random.Random(seed)
    cases = []
    for i, name, last in ((0, "leader", 1600), (0, "leader", 8400), (2, "A", 900), (3, "B", 900), (4, "idle", 1900), (-1, "seal", 1600), (-1, "seal", 12_700)):
        for t in range(250 if last != 8400 and last != 12_700 else last - 700, last, 83):
            for wire in (1, 2):
                runs = frame(coded(payload(rnd, 1)), False, rnd.randint)
                j = i % len(runs)
                mask, ns = runs[j]
                t0 = t + rnd.randrange(83)
                if ns - t0 - 250 >= 250:
                    runs[j:j + 1] = [[mask, t0], [mask ^ wire, 250], [mask, ns - t0 - 250]]
                    cases.append(("%s, a glitch on %s at %d" % (name, WIRES[wire - 1], t0), runs, IDLE))
        cases.append(good(rnd))
    return cases


def cases_long(seed, mode):
    """Every legal length at full speed, with bytes that cost the chip the most and the least time, and too many bytes."""
    rnd = random.Random(seed)
    cases = [("%d times %d" % (n, b), frame(coded([b] * n), False, shortest), IDLE) for n in (1, 2, 16, 32) for b in (0, 255)]
    cases += [good(rnd, n, shortest) for n in range(1, 33)]
    for n in (33, 34, 62, 63, 64, 65, 66, 95, 130):
        cases += [("%d bytes" % n, frame(coded(payload(rnd, n)), False, rnd.randint), IDLE), good(rnd)]
    cases += [("66 zeros and a good frame's bytes", frame([0] * 64 + coded([0, 0]), False, rnd.randint), IDLE), good(rnd)]
    return cases


def cases_rearm(seed, mode):
    """Ready again after exactly 50 us, and after any longer time."""
    rnd = random.Random(seed)
    cases = [good(rnd)]
    for idle in (50_000, 50_001, 50_020, 50_100, 61_000, 400_000, 2_500_000):
        cases += [("breaks off", frame(coded(payload(rnd, 2)), False, rnd.randint)[:rnd.choice((1, 3, 4, 9))], IDLE), good(rnd, idle=idle), good(rnd, idle=idle)]
    return cases


CASES = {n[6:]: f for n, f in list(globals().items()) if n.startswith("cases_")}


def run(name, seed=1, mode="vary", phase=0):
    cases = CASES[name](seed, mode)
    requester = Requester(cases)
    trace, _ = play(requester, str(HERE / "candidate.py"), WIRES, phase, 1 << 40)
    faults, delays = judge(cases, requester.sent, trace)
    silent = sum(expected(runs) is None for _, runs, _ in cases)
    print("%s %s seed %d mode %s phase %d: %d requests, %d of them damaged, %d answers after %d to %d ns" % (
        "FAIL" if faults else "PASS", name, seed, mode, phase, len(cases), silent, len(delays), min(delays, default=0), max(delays, default=0)), flush=True)
    for fault in faults[:20]:
        print("   ", fault)
    return faults


def test_example(): assert not run("example")
def test_forty_vary(): assert not run("forty", 1)
def test_forty_min(): assert not run("forty", 2, "min", 7)
def test_forty_max(): assert not run("forty", 3, "max", 14)
def test_damage(): assert not run("damage", 4, phase=20)
def test_limits(): assert not run("limits", 5)
def test_glitch(): assert not run("glitch", 8)
def test_long(): assert not run("long", 6)
def test_rearm(): assert not run("rearm", 7)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("names", nargs="*", default=list(CASES))
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--mode", choices=("vary", "min", "max"), default="vary")
    parser.add_argument("--phase", type=int, default=0)
    a = parser.parse_args()
    sys.exit(any([bool(run(n, a.seed, a.mode, a.phase)) for n in a.names]))
