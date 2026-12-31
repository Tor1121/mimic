"""Silver Loom: a requester and a judge written from the sheet alone, and what they say about candidate.py.

    python3 -m pytest -q test_candidate.py              everything here on the chip's model
    INVENTED_VERILOG=1 python3 -m pytest -q ...         the same on its Verilog as well (make -C verif/replay)
    python3 test_candidate.py SEED [vary|min|max] [PHASE] [CANDIDATE]      one run of 40 requests

It looks for verif/invented/play.py in MIMIC (the repository), or above this file, or in the directory you are in.
"""
import os
from pathlib import Path
import random
import sys

import pytest

HERE = Path(__file__).resolve().parent


def repository():
    places = [os.environ.get("MIMIC"), Path.cwd(), *Path.cwd().parents, HERE, *HERE.parents]
    for place in filter(None, places):
        for root in (Path(place), Path(place) / "mimic"):
            if (root / "verif/invented/play.py").is_file():
                return root
    raise RuntimeError("set MIMIC to the unpacked repository")


sys.path.insert(0, str(repository() / "verif/invented"))
from play import play  # noqa: E402

IDLE = 20_000


# ---- the sheet, page 2 --------------------------------------------------------------------------------------
def pack(x):
    c = (sum((a ^ x[j - 1]) * (j + 1) for j, a in enumerate(x)) + x[-1]) % 256
    r = (len(x) + 1) // 2
    return x[:r] + [c] + x[r:]


def unpack(coded):
    n = len(coded) - 1
    if not 1 <= n <= 32:
        return None
    r = (n + 1) // 2
    x = coded[:r] + coded[r + 1:]
    return x if pack(x) == coded else None


def operate(s, x):
    s, y = list(s), []
    for a in x:
        i, j = a % 4, (a >> 2) % 4
        s[i], s[j] = s[j], s[i]
        y.append((a & 240) + 4 * s[i] + s[j])
    return y, s


# ---- the sheet, page 1. A run is [mask, ns]. Masks are those of the sheet, before the pins ---------------------
PINS = ("AB", "BA")             # who is bit 0, who is bit 1: request, answer


def runs_of(coded, d, pick, leader=None):
    """A whole frame. pick(lo, hi) chooses every length."""
    h = 8 + d
    leader = leader or pick(650 * h, 691 * h - 1)
    u = leader // h
    runs = [[1, leader], [0, pick(u, u + 150)]]
    for b in coded:
        for v in (b >> 4, b & 15):
            for mask, k in ((1, 1 + v % 4), (2, 1 + (v // 4 ^ v % 4)), (1, 4 - v % 4), (0, 1)):
                runs.append([mask, pick(k * u, k * u + 150)])
    return runs + [[2, pick(12 * u, 12 * u + 150)]]


def read_frame(runs, d):
    """The payload, or None if one rule of the sheet is broken."""
    h = 8 + d
    if len(runs) < 3 or runs[0][0] != 1 or not 650 * h <= runs[0][1] <= 691 * h - 1:
        return None
    u = runs[0][1] // h

    def units(run, mask):
        k = run[1] // u
        return k if run[0] == mask and k * u <= run[1] <= k * u + 150 else 0

    if units(runs[1], 0) != 1 or units(runs[-1], 2) != 12 or not 7800 <= runs[-1][1] <= 8430:
        return None
    body, groups = runs[2:-1], []
    if len(body) % 8:
        return None
    for i in range(0, len(body), 4):
        one, two, three, gap = (units(r, m) for r, m in zip(body[i:i + 4], (1, 2, 1, 0)))
        low = one - 1
        if not (1 <= one <= 4 and 1 <= two <= 4 and three == 4 - low and gap == 1):
            return None
        groups.append(4 * (two - 1 ^ low) + low)
    return unpack([16 * a + b for a, b in zip(groups[::2], groups[1::2])])


class Requester:
    """Sends the frames of `cases`, each a list of runs, after `rest(lo)` ns of idle. `rest` can also be a list."""

    def __init__(self, cases, rest=lambda lo: lo, first=IDLE):
        self.cases = cases
        self.rest = rest if callable(rest) else lambda lo: rest[self.sent - 1]
        self.sent = 0
        self.queue = []
        self.next = first
        self.low = set()            # what this side pulls low
        self.bus = {"A": 1, "B": 1}

    def step(self, now, changes, wake):
        self.bus.update(changes)
        drive = {}
        if wake and now == self.next:
            if not self.queue:
                at = now
                for mask, ns in self.cases[self.sent]:
                    self.queue.append((at, {w for i, w in enumerate(PINS[0]) if mask >> i & 1}))
                    at += ns
                self.queue.append((at, set()))
                self.sent += 1
            at, low = self.queue.pop(0)
            drive = {w: 0 if w in low else None for w in low ^ self.low}
            self.low = low
            self.next = self.queue[0][0] if self.queue else None
        if changes and not self.queue:
            idle = all(self.bus.values())
            self.next = now + self.rest(IDLE) if idle and self.sent < len(self.cases) else None
        return drive, self.next


# ---- the judge: only the wires -------------------------------------------------------------------------------
def exchanges(trace, end):
    """[(start, [[pins low, ns], ...]), ...]: what happened between two times of 20 us of idle."""
    low, last, found, edges = "", 0, [], {}
    for now, changes in trace:
        for wire, level in changes.items():
            assert now - edges.get(wire, -250) >= 250, "%s changes too fast at %d" % (wire, now)
            edges[wire] = now
            low = low.replace(wire, "") if level else "".join(sorted(low + wire))
        if last == 0 or not was and now - last >= IDLE:     # noqa: F821
            found.append((now, []))
        else:
            found[-1][1].append([was, now - last])          # noqa: F821
        was, last = low, now
    assert not low and end - last >= IDLE, "the wires do not come to rest"
    return found


def masks(runs, d):
    a, b = PINS[d]
    return [[{"": 0, a: 1, b: 2}.get(low, 3), ns] for low, ns in runs]


def judge(trace, end, cases):
    """Every request got what the sheet asks for. Returns the delays."""
    found, s, delays = exchanges(trace, end), [0, 1, 2, 3], []
    assert len(found) == len(cases), "%d exchanges, %d requests" % (len(found), len(cases))
    for n, ((_, runs), sent) in enumerate(zip(found, cases)):
        name = "request %d: " % n
        assert masks(runs[:len(sent)], 0) == [list(r) for r in sent], name + "not what was sent"
        x, answer = read_frame(sent, 0), runs[len(sent):]
        if x is None:
            assert not answer, name + "an answer to a damaged request"
            continue
        y, s = operate(s, x)
        assert answer, name + "no answer"
        delay, t = answer[0][1], 1800 * (x[0] % 4)
        assert answer[0][0] == "" and 2100 + t <= delay <= 3700 + t, name + "delay %d" % delay
        assert read_frame(masks(answer[1:], 1), 1) == y, name + "a wrong answer"
        delays.append(delay - t)
    return delays


# ---- damage. Each returns runs that the sheet calls invalid ------------------------------------------------------
def bad_check(r, x, pick):
    coded = pack(x)
    coded[(len(x) + 1) // 2] ^= 1 << r.randrange(8)
    return runs_of(coded, 0, pick)


def bad_leader(r, x, pick):
    return runs_of(pack(x), 0, pick, 700 * 8) if r.random() < .3 else \
        [[1, r.choice((4000, 5100, 5628, 5850, 6100, 6218, 7000))]] + runs_of(pack(x), 0, pick)[1:]


def broken_off(r, x, pick):
    runs = runs_of(pack(x), 0, pick)
    j = r.randrange(1, len(runs))
    while not runs[j - 1][0]:
        j -= 1
    return runs[:j]


def bad_length(r, x, pick):
    """One run at least 100 ns outside its limits, and 100 ns from every other legal length."""
    runs = runs_of(pack(x), 0, pick)
    u = runs[0][1] // 8
    n = r.randrange(1, len(runs))
    legal = [(k * u, k * u + 150) for k in ((1, 2, 3, 4) if n < len(runs) - 1 else (12,))]
    while True:
        ns = r.randrange(300, 3400) if n < len(runs) - 1 else r.choice((r.randrange(5000, 7700), r.randrange(8531, 12000)))
        if all(ns <= lo - 200 or ns >= hi + 200 for lo, hi in legal):
            runs[n][1] = ns
            return runs


def lost_group(r, x, pick):
    runs = runs_of(pack(x), 0, pick)
    at = 2 + 4 * r.randrange((len(runs) - 3) // 4)
    return runs[:at] + runs[at + 4:]


def wrong_third(r, x, pick):
    """The third run of a group has a legal length, but not 4 - v%4."""
    runs = runs_of(pack(x), 0, pick)
    u, at = runs[0][1] // 8, 4 + 4 * r.randrange((len(runs) - 3) // 4)
    k = r.choice([k for k in (1, 2, 3, 4) if k != runs[at][1] // u])
    runs[at][1] = pick(k * u, k * u + 150)
    return runs


def wrong_mask(r, x, pick):
    runs = runs_of(pack(x), 0, pick)
    n = r.randrange(len(runs))
    near = {runs[i][0] for i in (n - 1, n, n + 1) if 0 <= i < len(runs)}
    runs[n][0] = r.choice([m for m in (1, 2, 3) if m not in near] or [3])
    return runs


def no_gap(r, x, pick):
    runs = runs_of(pack(x), 0, pick)
    del runs[-2]
    return runs


def no_bytes(r, x, pick):
    return runs_of([], 0, pick)


def too_long(r, x, pick):
    return runs_of(pack([r.randrange(256) for _ in range(33)]), 0, pick)


DAMAGE = [bad_check, bad_leader, broken_off, bad_length, lost_group, wrong_third, wrong_mask, no_gap, no_bytes]


def forty(seed, mode="vary", damage=DAMAGE):
    """One run as the brief describes it: every length of message, 12 of 40 damaged."""
    r = random.Random(seed)
    pick = {"vary": random.Random(seed + 1).randint, "min": min, "max": max}[mode]
    lengths = {0: 1, 1: 2, 3: 32, 5: 3, 6: 4, 9: 8, 12: 16, 28: 1, 35: 1, 39: 5}
    wrong = dict(zip(r.sample([n for n in range(40) if n not in lengths], 12),
                     r.sample(damage * 12, 12)))
    cases = []
    for n in range(40):
        x = [r.randrange(256) for _ in range(lengths.get(n) or r.randint(1, 7))]
        cases.append(wrong[n](r, x, pick) if n in wrong else runs_of(pack(x), 0, pick))
    return cases


CANDIDATE = os.environ.get("CANDIDATE", str(HERE / "candidate.py"))


def run(cases, phase=0, candidate=CANDIDATE, **more):
    trace, end = play(Requester(cases, **more), candidate, "AB", phase)
    return judge(trace, end, cases)


# ---- tests ---------------------------------------------------------------------------------------------------
def low_at(trace):
    low, seen = set(), []
    for now, changes in trace:
        for w, v in changes.items():
            (low.discard if v else low.add)(w)
        seen.append("%d/%s" % (now, "".join(sorted(low)) or "-"))
    return seen


EXAMPLE = """20000/A 25200/- 25850/A 28450/B 31050/A 31700/- 32350/A 33650/B 34300/A 36250/-
36900/A 37550/B 40150/A 42750/- 43400/A 46000/B 47950/A 48600/- 49250/A 49900/B
52500/A 55100/- 55750/A 57700/B 58350/A 59650/- 60300/B 68100/-""".split()
EXAMPLE_ANSWER = """72000/B 77850/- 78500/B 81100/A 83700/B 84350/- 85000/B 86300/A 86950/B 88900/-
89550/B 90200/A 92800/B 95400/- 96050/B 98650/A 100600/B 101250/- 101900/B
102550/A 105150/B 107750/- 108400/B 110350/A 111000/B 112300/- 112950/A 120750/-""".split()


def spans(printed):
    items = [(int(t), pins.strip("-")) for t, pins in (e.split("/") for e in printed)]
    return [[pins, b - a] for (a, pins), (b, _) in zip(items, items[1:])]


def test_the_requester_and_the_judge_read_the_sheet():
    """The printed exchange, both ways."""
    assert masks(spans(EXAMPLE), 0) == runs_of(pack([0x35, 0xCA]), 0, min)
    assert masks(spans(EXAMPLE_ANSWER), 1) == runs_of(pack([0x35, 0xCA]), 1, min)
    assert operate([0, 1, 2, 3], [0x35, 0xCA]) == ([0x35, 0xCA], [0, 1, 2, 3])


def test_what_is_called_damaged_is_invalid():
    r = random.Random(1)
    for n in range(3000):
        x = [r.randrange(256) for _ in range(r.randint(1, 9))]
        pick = r.choice((min, max, r.randint))
        assert read_frame(runs_of(pack(x), 0, pick), 0) == x
        for make in DAMAGE + [too_long]:
            assert read_frame(make(r, x, pick), 0) is None, make


def test_the_printed_exchange():
    cases = [runs_of(pack([0x35, 0xCA]), 0, min)]
    trace, end = play(Requester(cases), CANDIDATE, "AB")
    judge(trace, end, cases)
    assert low_at(trace)[:len(EXAMPLE)] == EXAMPLE


@pytest.mark.parametrize("seed, mode, phase", [(1, "vary", 0), (2, "vary", 7), (3, "vary", 14), (4, "vary", 20),
                                               (5, "min", 3), (6, "max", 11)])
def test_forty_requests(seed, mode, phase):
    run(forty(seed, mode), phase)


def test_every_length():
    r = random.Random(7)
    run([runs_of(pack([r.randrange(256) for _ in range(n)]), 0, r.choice((min, max, r.randint)))
         for n in [32, *range(1, 33)]], 5)


@pytest.mark.parametrize("make", DAMAGE + [too_long], ids=lambda f: f.__name__)
def test_every_damage_and_then_a_good_message(make):
    """The good one starts after the shortest idle time, and its answer shows that the state was kept."""
    r, cases = random.Random(make.__name__), []
    for _ in range(12):
        pick = r.choice((min, max, r.randint))
        for damaged in (True, False):
            x = [r.randrange(256) for _ in range(r.randint(1, 3))]
            cases.append(make(r, x, pick) if damaged else runs_of(pack(x), 0, pick))
    run(cases, r.randrange(21))


def test_the_limits_of_the_leader_and_of_every_run():
    """Every U, and every run at its shortest, its longest or anything between."""
    r = random.Random(8)
    cases = [runs_of(pack([r.randrange(256), r.randrange(256)]), 0,
                     lambda lo, hi: r.choice((lo, hi, r.randint(lo, hi))), 8 * u + r.choice((0, 7)))
             for u in range(650, 691)]
    run(cases, 13, rest=lambda lo: lo + r.randrange(300))


def test_the_limits_of_idle():
    """100 ns too little: silence, also after power-up. 20 us: an answer."""
    r = random.Random(9)
    good = [runs_of(pack([r.randrange(256) for _ in range(2)]), 0, r.randint) for _ in range(8)]
    for phase in (0, 6, 12, 18):
        rests = [20_000, 19_900, 20_000, 20_000, 19_900, 19_900, 20_000]
        trace, end = play(Requester(good, rests, first=19_900), CANDIDATE, "AB", phase)
        answered, s = [], [0, 1, 2, 3]
        at = 0
        flat = [run for _, runs in exchanges(trace, end) for run in runs + [["", IDLE]]]
        for sent in good:
            assert masks(flat[at:at + len(sent)], 0) == [list(q) for q in sent]
            at += len(sent)
            answered.append(flat[at][1] < 10_000)
            if answered[-1]:
                y, s = operate(s, read_frame(sent, 0))
                n = len(runs_of(pack(y), 1, min))
                assert read_frame(masks(flat[at + 1:at + 1 + n], 1), 1) == y
                at += 1 + n
            at += 1
        assert answered == [False, True, False, True, True, False, False, True], phase


def test_nonsense_on_the_wires():
    """Wires that hang low, short pulses, a second message without a pause: then a good message."""
    r, cases = random.Random(10), []
    for n in range(30):
        x = [r.randrange(256) for _ in range(2)]
        good = runs_of(pack(x), 0, r.randint)
        bad = [[[1 + n % 3, r.choice((300, 5_300, 9_950, 15_900, 26_700, 60_000))]],
               [[i % 3 + 1, r.randint(250, 900)] for i in range(r.randint(1, 40))],
               good + [[0, r.randint(400, 19_000)]] + good][n % 3]
        if n % 3 == 2:
            good[-3][1] += 400              # the first of the two is damaged
        if read_frame(bad, 0) is None:
            cases += [bad, runs_of(pack(x), 0, r.randint)]
    run(cases, 17)


def main():
    seed = int(sys.argv[1])
    mode = sys.argv[2] if len(sys.argv) > 2 else "vary"
    phase = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    cases = forty(seed, mode)
    delays = run(cases, phase, sys.argv[4] if len(sys.argv) > 4 else CANDIDATE)
    print("pass", seed, mode, phase, "%d answers, %d to %d ns after the earliest time" % (
        len(delays), min(delays) - 2100, max(delays) - 2100))


if __name__ == "__main__":
    main()
