"""Amber Stair: a requester and a referee written from the sheet alone, and the runs of the candidate.

    python3 test_candidate.py [--repo MIMIC] [--mode vary|min|max] [--seed N] [--phase NS]
                              [--plan mixed|damage|worst|lengths] [--count N] [--candidate FILE]
    MIMIC_REPO=MIMIC python3 -m pytest -q test_candidate.py

MIMIC is the unpacked repository of the chip. INVENTED_VERILOG=1 runs its Verilog as well.
The referee sees only the wires. It decodes every request itself, by the exact limits of the
sheet, and so knows what the answer must be, or that there must be none.
"""
import argparse
import os
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
QUIET = 20_000
DIGIT, LONG, SEAL = range(3)


def find_play(repo=None):
    places = [Path(p) for p in (repo, os.environ.get("MIMIC_REPO")) if p]
    places += [d / "mimic" for d in (HERE, *HERE.parents)] + [Path.cwd(), *Path.cwd().parents]
    for place in places:
        if (place / "verif/invented/play.py").is_file():
            sys.path.insert(0, str(place / "verif/invented"))
            from play import play
            return play
    raise SystemExit("where is the repository of the chip? Use --repo or MIMIC_REPO")


# ---------------------------------------------------------------- the sheet

def check(x, d):
    return (sum((a >> 4) + 17 * (a & 15) for a in x) + d) % 256


def pack(x, d):
    return x[::2] + [check(x, d)] + x[1::2]


def operate(s, x):
    y = []
    for a in x:
        y.append(s.index(a) if a in s else a)
        s = ([a] + [z for z in s if z != a])[:6]
    return y, s


def units(coded):
    """The runs after the leader, in units: high, low, high, ..."""
    ks = [1]
    for byte in coded:
        for v in (byte & 15, byte >> 4):
            ks += [1 + v % 4, 1 + v // 4, 1 + (v % 4 + v // 4) % 4, 5]
    return ks + [12]


def frame(coded, d, pick):
    """Durations of a frame, low first."""
    h = 9 if d else 8
    lead = pick(650 * h, 691 * h - 1)
    u = lead // h
    return [lead] + [pick(k * u, k * u + 150) for k in units(coded)]


def decode(runs, d):
    """The payload of a frame, or None. runs are durations, low first, ending with a low."""
    h = 9 if d else 8
    if len(runs) < 3 or not 650 * h <= runs[0] <= 691 * h - 1 or len(runs) % 2 == 0:
        return None
    u, ks = runs[0] // h, []
    for run in runs[1:]:
        k = next((k for k in (1, 2, 3, 4, 5, 12) if k * u <= run <= k * u + 150), None)
        if k is None:
            return None
        ks.append(k)
    if ks[0] != 1 or ks[-1] != 12 or len(ks) % 8 != 2:
        return None
    groups = []
    for i in range(1, len(ks) - 1, 4):
        a, b, c, rest = ks[i:i + 4]
        if max(a, b, c) > 4 or rest != 5 or c != 1 + (a + b - 2) % 4:
            return None
        groups.append(a - 1 + 4 * (b - 1))
    coded = [lo | hi << 4 for lo, hi in zip(groups[::2], groups[1::2])]
    if not 2 <= len(coded) <= 33:
        return None
    n = len(coded) - 1
    half = (n + 1) // 2
    x = [0] * n
    x[::2], x[1::2] = coded[:half], coded[half + 1:]
    return x if coded[half] == check(x, d) else None


# ---------------------------------------------------------------- the requester

class Requester:
    """Sends lists of durations on A, low first. Each starts when both wires were high for its pause."""

    def __init__(self, messages):
        self.messages = list(messages)          # (pause, durations)
        self.edges, self.level, self.last = [], {"A": 1, "B": 1}, 0

    def alarm(self):
        if self.edges:
            return self.edges[0][0]
        if self.messages and all(self.level.values()):
            return self.last + self.messages[0][0]
        return None

    def step(self, now, changes, wake):
        for wire, level in changes.items():
            self.level[wire], self.last = level, now
        drive = {}
        if wake and not self.edges and self.alarm() == now:
            _, runs = self.messages.pop(0)
            t, self.edges = now, []
            for i, run in enumerate(runs):
                self.edges.append((t, None if i % 2 else 0))
                t += run
            self.edges.append((t, None))
        if wake and self.edges and self.edges[0][0] == now:
            drive["A"] = self.edges.pop(0)[1]
            if not self.edges:
                self.last = now
        return drive, self.alarm()


# ---------------------------------------------------------------- the referee

def judge(trace, end, count):
    """Raises an error unless every exchange on the wires is what the sheet asks for. Returns the answers."""
    exchanges, last, level = [], 0, {"A": 1, "B": 1}
    recent = {}
    for t, changes in trace:
        if all(level.values()) and t - last >= QUIET:
            exchanges.append({"A": [], "B": []})
        assert exchanges, "a change before the first pause"
        for wire, new in changes.items():
            assert t - recent.get(wire, -250) >= 250, "%d: edges on %s are too close" % (t, wire)
            recent[wire] = t
            exchanges[-1][wire].append(t)
            level[wire] = new
        last = t
    assert all(level.values()) and end - last >= QUIET
    assert len(exchanges) == count, "%d exchanges, not %d" % (len(exchanges), count)
    state, answers = [], []
    for number, wires in enumerate(exchanges):
        a, b = wires["A"], wires["B"]
        runs = [q - p for p, q in zip(a, a[1:])]
        closed = next((i + 1 for i in range(0, len(runs), 2) if 7800 <= runs[i] <= 8430), len(runs))
        x = decode(runs[:closed], 0)
        if x is None:
            assert not b, "exchange %d: expected silence" % number
            answers.append(None)
            continue
        y, state = operate(state, x)
        assert b, "exchange %d: no answer" % number
        assert 4000 <= b[0] - a[closed] <= 12000, "exchange %d: the answer starts after %d" % (number, b[0] - a[closed])
        got = decode([q - p for p, q in zip(b, b[1:])], 1)
        assert got == y, "exchange %d: %s, not %s" % (number, got, y)
        answers.append(y)
    return answers


# ---------------------------------------------------------------- messages

def picker(rng, mode):
    return {"vary": rng.randint, "min": min, "max": max,
            "ends": lambda lo, hi: rng.choice((lo, hi))}[mode]


def payload(rng, n):
    kind = rng.randrange(3)                     # repeated bytes, so that the list is used
    few = [rng.randrange(256) for _ in range(rng.randint(2, 8))]
    return [rng.choice(few) if kind else rng.randrange(256) for _ in range(n)]


def apart(length, others):
    return all(abs(length - other) >= 100 for other in others) and length >= 250


KINDS = ("check direction leader cut cut_high timing near group half seal_u long empty glitch order early "
         "early_after stuck swap answer_frame noise noise_early").split()


def damaged(rng, mode, kind):
    """(messages, n) of a request that must stay without an answer."""
    pick = picker(rng, mode)
    x = payload(rng, rng.choice((1, 2, 3, 5, 9)))
    coded = pack(x, 0)
    runs = frame(coded, 0, pick)
    u, ks = runs[0] // 8, units(coded)
    if kind == "check":
        i = rng.randrange(len(coded))
        coded[i] ^= 1 << rng.randrange(8)
        runs = frame(coded, 0, pick)
    elif kind == "direction":
        runs = frame(pack(x, 1), 0, pick)
    elif kind == "leader":                      # also those of an answer and of a seal
        runs[0] = rng.choice((5100, 5628, 5000, 5800, 6000, 6218, 4400, 3300, 2600, 1300, 700, 250, 7700, 8000,
                              8531, 9000, 10_667 + 5300, 12_000, 21_333 + 5300))
    elif kind == "cut":                         # released in the middle, always after a low
        runs = runs[:rng.randrange(0, len(runs) - 1, 2) + 1]
    elif kind == "cut_high":                    # the last low is of any length
        runs = runs[:rng.randrange(0, len(runs) - 1, 2) + 1]
        runs[-1] = rng.choice((250, 1000, 3000, 6000, 15_000))
    elif kind == "timing":                      # clearly between the lengths that mean something
        i = rng.randrange(1, len(runs))
        runs[i] = rng.choice((250, 400, 500, 1000, 1070, 1200, 1700, 2400, 3080, 3800, 4500, 7000, 9000, 11_500))
    elif kind == "near":                        # as close to the limits as the interface allows
        i = rng.randrange(1, len(runs))
        k = ks[i - 1]                           # REPORT.md says why not 100 for k = 5 and the seal
        off = {5: 102, 12: 160}.get(k, 100)
        runs[i] = rng.choice((k * u - off, k * u + 150 + off))
    elif kind == "group":                       # one run of a group has another legal length
        i = rng.randrange(2, len(runs) - 1)
        k = rng.choice([k for k in (1, 2, 3, 4, 5) if k != ks[i - 1]])
        runs[i] = pick(k * u, k * u + 150)
    elif kind == "half":                        # the seal after half a byte, or after part of a group
        cut = rng.randrange(1, 8)
        if cut % 2:
            cut -= 1
        cut = cut or 4
        runs = runs[:-1 - cut] + runs[-1:]
    elif kind == "seal_u":                      # a legal length for a seal, but not for this U
        runs = frame(coded, 0, pick)
        fast = rng.random() < 0.5
        lead = 5200 if fast else 5527
        u = lead // 8
        runs = [lead] + [pick(k * u, k * u + 150) for k in units(coded)]
        runs[-1] = rng.randint(12 * u + 330, 8430) if fast else rng.randint(7800, 12 * u - 200)
    elif kind == "long":
        runs = frame(pack(payload(rng, rng.choice((33, 34))), 0), 0, pick)
    elif kind == "empty":
        runs = frame([0] if rng.random() < 0.5 else [], 0, pick)
    elif kind == "glitch":                      # one or two very short pulses inside a run
        i = rng.randrange(0, len(runs))
        cut = [250, rng.choice((250, 300, 400))] if rng.random() < 0.7 else [rng.randint(250, 550), 250]
        if runs[i] < sum(cut) + 250:
            cut = [250, 250]
        if runs[i] >= sum(cut) + 250:
            rest = runs[i] - sum(cut)
            new = rng.choice(([cut[0], cut[1], rest], [rest, cut[1], cut[0]]))
        else:
            new = [250]
        runs[i:i + 1] = new
    elif kind == "order":                       # the leader is not alone
        runs = [runs[0], 5 * u + 50] + runs[2:]
    elif kind == "early":                       # a good frame, but only 19.9 us after a broken one
        runs = [runs[0], runs[1], runs[2], 19_900] + frame(coded, 0, pick)
    elif kind == "early_after":                 # the same after a frame that was closed and wrong
        bad = frame([coded[0] ^ 1] + coded[1:], 0, pick)
        runs = bad + [rng.choice((19_900, 8000, 3300))] + frame(coded, 0, pick)
    elif kind == "stuck":
        i = rng.randrange(0, len(runs), 2)
        runs[i] = rng.choice((20_500, 50_000, 10_667 + runs[i], 21_333 + runs[i]))
    elif kind == "swap":                        # a sender whose speed changes after the leader
        slow = rng.random() < 0.5
        runs = [5200 if slow else 5527] + [pick(k * v, k * v + 150) for v in (690 if slow else 650,)
                                           for k in units(coded)]
        if max(ks[:-1]) < 5:
            runs[-1] = 3000
    elif kind in ("noise", "noise_early"):      # very short and other runs, and then the shortest pause or a bit less
        runs = [rng.choice((250, rng.randint(250, 700), rng.randint(250, 7000))) for _ in range(rng.randrange(1, 12, 2))]
        if kind == "noise_early":
            runs += [19_900] + frame(coded, 0, pick)
    elif kind == "answer_frame":
        runs = frame(pack(x, 1), 1, pick)
    return runs


def requests(seed, mode, plan, count):
    rng = random.Random("%s %s %s" % (seed, mode, plan))
    pick = picker(rng, mode)
    result = []

    def good(n):
        result.append(frame(pack(payload(rng, n), 0), 0, pick))
    if plan == "mixed":                         # as the brief describes it: 40 requests, a quarter damaged
        lengths = [1, 2, 7, 32, 3, 4, 8, 16, 31] + [rng.randint(1, 7) for _ in range(19)]
        for n in lengths:
            good(n)
        for kind in ("check leader cut timing near group half seal_u glitch early swap cut_high").split():
            result.insert(rng.randint(1, len(result)), damaged(rng, mode, kind))
    elif plan == "damage":                      # every kind, each followed by a good message
        i = 0
        while len(result) < count:
            result.append(damaged(rng, mode, KINDS[(i + seed) % len(KINDS)]))
            good(rng.randint(1, 3))
            i += 1
    elif plan == "worst":                       # only the longest messages
        for _ in range(count or 8):
            good(32)
    else:
        for n in range(1, 33):
            good(n)
    result = result[:count] if count else result
    longer = 0 if mode in ("min", "max", "ends") else 1
    return [(QUIET + longer * rng.choice((0, 0, rng.randint(0, 30_000))), runs) for runs in result]


def run(play, candidate, seed=0, mode="vary", phase=0, plan="mixed", count=None, trace_file=None):
    messages = requests(seed, mode, plan, count if count else 40 if plan == "damage" else None)
    trace, end = play(Requester(messages), candidate, "AB", phase, 200_000_000)
    if trace_file:
        Path(trace_file).write_text("\n".join("%d %s" % e for e in trace))
    answers = judge(trace, end, len(messages))
    for (_, runs), answer in zip(messages, answers):        # nothing was counted as damaged by mistake
        closed = next((i + 1 for i in range(0, len(runs), 2) if 7800 <= runs[i] <= 8430), len(runs))
        assert (decode(runs[:closed], 0) is None) == (answer is None)
    return answers, trace


def worked_exchange(play, candidate, phase=0):
    """The request printed on the sheet, edge by edge."""
    times = """20000 25200 25850 27150 28450 30400 33650 36250 36900 39500 42750 44700 47300 48600 51850 52500
        53150 53800 57050 59000 60950 61600 64850 65500 68100 70700 73950 81750""".split()
    times = [int(t) for t in times]
    runs = [b - a for a, b in zip(times, times[1:])]
    assert runs == frame(pack([0x35, 0xCA], 0), 0, min) and decode(runs, 0) == [0x35, 0xCA]
    answer = [5850] + [650 * k for k in units([0x35, 0x0F, 0xCA])]          # as it is printed
    assert answer == frame(pack([0x35, 0xCA], 1), 1, min) and sum(answer) == 149_450 - 85_750
    trace, end = play(Requester([(20000, runs)]), candidate, "AB", phase)
    assert [t for t, c in trace if "A" in c] == times
    assert judge(trace, end, 1) == [[0x35, 0xCA]]


# ---------------------------------------------------------------- pytest and the command line

def test_worked_exchange():
    worked_exchange(find_play(), HERE / "candidate.py")


def pytest_generate_tests(metafunc):
    if "case" in metafunc.fixturenames:
        metafunc.parametrize("case", [("mixed", "vary", 1, 0), ("mixed", "min", 2, 7), ("mixed", "max", 3, 14),
                                      ("mixed", "ends", 4, 20), ("damage", "vary", 5, 7), ("damage", "min", 6, 20),
                                      ("worst", "min", 7, 14)], ids=lambda c: "-".join(map(str, c)))


def test_run(case):
    plan, mode, seed, phase = case
    run(find_play(), HERE / "candidate.py", seed, mode, phase, plan)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo")
    parser.add_argument("--candidate", default=str(HERE / "candidate.py"))
    parser.add_argument("--mode", default="vary", choices=("vary", "min", "max", "ends"))
    parser.add_argument("--plan", default="mixed", choices=("mixed", "damage", "worst", "lengths", "sheet"))
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--phase", type=int, default=0)
    parser.add_argument("--count", type=int)
    parser.add_argument("--trace")
    a = parser.parse_args()
    play = find_play(a.repo)
    name = " ".join(map(str, (a.plan, a.mode, "seed", a.seed, "phase", a.phase)))
    try:
        if a.plan == "sheet":
            worked_exchange(play, a.candidate, a.phase)
            print("PASS", name)
            return
        answers, trace = run(play, a.candidate, a.seed, a.mode, a.phase, a.plan, a.count, a.trace)
    except (AssertionError, RuntimeError) as error:
        print("FAIL", name, error)
        sys.exit(1)
    print("PASS", name, "%d requests, %d silent, %d edges" % (len(answers), answers.count(None), len(trace)))


if __name__ == "__main__":
    main()
