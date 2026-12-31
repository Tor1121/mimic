"""The test of candidate.py (Chalk Garden, sheet 23), written from the sheet alone.

    MIMIC=/path/to/mimic python3 -m pytest -q test_candidate.py       everything, some minutes
    MIMIC=/path/to/mimic python3 test_candidate.py MODE SEED PHASE    one run of 40 requests

MIMIC is the unpacked repository. Without it the directories around this file are searched.
With INVENTED_VERILOG=1 (after `make -C verif/replay`) the chip's Verilog runs along.

`Requester` sends requests, listens, and starts the next one exactly 20,000 ns after the last
edge on the wire. `judge` then looks at nothing but the recorded edges. Neither uses anything
from candidate.py.
"""
import os
from pathlib import Path
import random
import sys

import pytest

HERE = Path(__file__).resolve().parent


def repository():
    places = [Path(os.environ["MIMIC"])] if "MIMIC" in os.environ else []
    for base in (HERE, *HERE.parents):
        places += [base, base / "mimic", base / "repo" / "mimic"]
    for place in places:
        if (place / "verif" / "invented" / "play.py").is_file():
            return place
    raise RuntimeError("set MIMIC to the unpacked repository")


sys.path.insert(0, str(repository() / "verif" / "invented"))
from play import play  # noqa: E402

CANDIDATE = HERE / "candidate.py"
QUIET = 20_000


# ---- the sheet ----------------------------------------------------------------------------

def checksum(x):
    return (sum((a % 16) ** 2 + (a // 16) ** 3 for a in x) + len(x)) % 256


def operation(x, s):
    y = []
    for a in x:
        t = a + s[0] + s[1]
        s = [t % 256, t // 256]
        y.append(s[0])
    return y, s


def units(coded, leader):
    """The frame as (level is low, k)."""
    runs = [(1, leader), (0, 1)]
    for b in coded:
        for g in range(4):
            v = b >> 2 * g & 3
            runs += [(1, 1 + v % 2), (0, 1 + v // 2), (1, 2 - v % 2), (0, 2 - v // 2)]
    return runs + [(1, 12)]


def coded_bytes(x):
    return x[::-1] + [checksum(x)]


def decode(spans, leader):
    """The payload of [(low, ns)], or None. Every rule of the sheet is checked."""
    ks = []
    for i, (low, ns) in enumerate(spans):
        k = [k for k in (1, 2, 8, 9, 12) if k * 650 <= ns <= k * 650 + 150]
        if not k or low != (i + 1) % 2:
            return None
        ks.append(k[0])
    body = ks[2:-1]
    if len(ks) < 3 or ks[0] != leader or ks[1] != 1 or ks[-1] != 12 or len(body) % 16:
        return None
    coded = []
    for i in range(0, len(body), 4):
        a, b, c, d = body[i:i + 4]
        if not {a, b, c, d} <= {1, 2} or a + c != 3 or b + d != 3:
            return None
        if i % 16 == 0:
            coded.append(0)
        coded[-1] |= (a - 1 | (b - 1) << 1) << i % 16 // 2
    if not 2 <= len(coded) <= 33:
        return None
    x = coded[:-1][::-1]
    return x if checksum(x) == coded[-1] else None


# ---- requests -----------------------------------------------------------------------------

def clock(mode, seed):
    r = random.Random(seed)
    return {"min": lambda k: k * 650, "max": lambda k: k * 650 + 150,
            "vary": lambda k: k * 650 + r.randint(0, 150)}[mode]


class Case:
    """One turn: the runs to send as [low, ns], and the pause before it."""

    def __init__(self, name, runs, wait=QUIET):
        self.name, self.runs, self.wait = name, [list(r) for r in runs], wait


def good(x, t, name="good", wait=QUIET):
    return Case(name, [(low, t(k)) for low, k in units(coded_bytes(x), 8)], wait)


class Requester:
    def __init__(self, cases):
        self.cases, self.index = cases, 0
        self.queue = []             # edges still to send, last one first
        self.next = cases[0].wait
        self.sent = []              # (first edge, last edge) of every case

    def step(self, now, changes, wake):
        drive = {}
        if wake and now == self.next:
            if not self.queue:
                t, edges = now, []
                for low, ns in self.cases[self.index].runs:
                    edges.append((t, 0 if low else None))
                    t += ns
                self.queue = [*edges, (t, None)][::-1]
                self.sent.append((now, t))
                self.index += 1
            drive = {"A": self.queue.pop()[1]}
            self.next = self.queue[-1][0] if self.queue else None
        if changes and not self.queue:
            released = changes["A"] == 1 and now >= self.sent[-1][1]
            more = self.index < len(self.cases)
            self.next = now + self.cases[self.index].wait if released and more else None
        return drive, self.next


def judge(cases, sent, trace):
    """Every answer: is it there, on time, legal and right? The list of what is wrong."""
    wrong, state = [], [0, 0]
    assert len(sent) == len(cases), "not every request was sent"
    times = [t for t, _ in trace]
    if any(b - a < 250 for a, b in zip(times, times[1:])):
        wrong.append("edges closer than 250 ns")
    for i, (case, (first, last)) in enumerate(zip(cases, sent)):
        until = sent[i + 1][0] if i + 1 < len(sent) else float("inf")
        turn = [(t, c["A"]) for t, c in trace if first <= t < until]
        request = [e for e in turn if e[0] <= last]
        answer = [e for e in turn if e[0] > last]
        ideal, t = [], first
        for low, ns in case.runs:
            ideal.append((t, 1 - low))
            t += ns
        if request != [*ideal, (t, 1)]:
            wrong.append("%d %s: the device disturbed the request" % (i, case.name))
            continue
        # The first seal closes reception, and what follows is ignored.
        end = next((j + 1 for j, (low, ns) in enumerate(case.runs) if low and 7800 <= ns <= 7950), None)
        x = decode(case.runs, 8) if end == len(case.runs) else None
        if x is None:
            if answer:
                wrong.append("%d %s: an answer to a wrong request" % (i, case.name))
            continue
        y, state = operation(x, state)
        if not answer:
            wrong.append("%d %s: no answer" % (i, case.name))
            continue
        delay = answer[0][0] - last
        lowest = 3100 + 3500 * (len(x) % 2)
        if not lowest <= delay <= lowest + 1500:
            wrong.append("%d %s: the answer starts after %d ns" % (i, case.name, delay))
        spans = [(1 - lev, b - a) for (a, lev), (b, _) in zip(answer, answer[1:])]
        if answer[-1][1] != 1 or decode(spans, 9) != y:
            wrong.append("%d %s: the answer is wrong" % (i, case.name))
    return wrong


def trial(cases, phase=0, candidate=CANDIDATE):
    requester = Requester(cases)
    trace, _ = play(requester, candidate, "A", phase)
    return judge(cases, requester.sent, trace), requester.sent, trace


# ---- scenarios ----------------------------------------------------------------------------

def damaged(kind, x, t, r):
    case = good(x, t, kind)
    runs = case.runs
    if kind == "check":
        case.runs = good(x, t).runs
        c = coded_bytes(x)
        c[-1] ^= 1 << r.randrange(8)
        case.runs = [[low, t(k)] for low, k in units(c, 8)]
    elif kind == "unknown":
        runs[0][1] = r.choice([5100, 5450, 5850, 6000, 4000, 7800, 9000, 1300, 650])
    elif kind == "short":
        n = 2 * r.randrange(len(runs) // 2) + 1
        del runs[n:]
    elif kind == "timing":
        i = r.randrange(1, len(runs) - 1)
        runs[i][1] = r.choice([250, 400, 550, 900, 1050, 1200, 1550, 2500])
    return case


def forty(mode, seed):
    """Forty requests: 28 good ones with 1 to 32 bytes, 12 damaged ones between them."""
    r, t = random.Random(seed), clock(mode, seed + 1)
    lengths = {0: 1, 1: 2, 3: 32, 5: 3, 8: 31, 12: 16, 28: 1, 35: 32, 39: 5}
    bad = r.sample([i for i in range(2, 39) if i not in lengths], 12)
    kinds = dict(zip(bad, ["check", "unknown", "short", "timing"] * 3))
    cases = []
    for i in range(40):
        x = [r.randrange(256) for _ in range(lengths.get(i, r.randint(1, 7)))]
        if i == 5:
            x = [0, 255, 0]
        cases.append(damaged(kinds[i], x, t, r) if i in kinds else good(x, t))
    return cases


def test_the_worked_exchange():
    """The trace on the sheet: a request of 35 CA, and what the answer must hold."""
    wrong, sent, trace = trial([good([0x35, 0xCA], clock("min", 0))])
    assert not wrong and sent == [(20_000, 80_450)]
    answer = [e for e in trace if e[0] > 80_450]
    spans = [(1 - a["A"], b - t) for (t, a), (b, _) in zip(answer, answer[1:])]
    assert decode(spans, 9) == [0x35, 0xFF]


@pytest.mark.parametrize("mode, seed, phase", [
    ("vary", 1, 0), ("vary", 2, 7), ("vary", 3, 14), ("min", 4, 20), ("max", 5, 3), ("min", 6, 11), ("max", 7, 17)])
def test_forty(mode, seed, phase):
    assert trial(forty(mode, seed), phase)[0] == []


def runs_of_every_kind(t):
    """Each run of a frame of three coded bytes in turn is too short or too long."""
    x = [0xE4, 0x1B]                    # every value of a group
    limits = {8: (5100, 5450), 1: (550, 900), 2: (1200, 1550), 12: (7700, 8050)}
    ks = [k for _, k in units(coded_bytes(x), 8)]
    for i, k in enumerate(ks):
        for ns in limits[k]:
            case = good(x, t, "run %d of %d ns" % (i, ns))
            case.runs[i][1] = ns
            yield case


def every_length(t):
    """The message breaks off after each low run."""
    x = [0x93, 0x4E]
    whole = good(x, t).runs
    for n in range(1, len(whole), 2):
        yield Case("cut after %d runs" % n, whole[:n])


def strange(t, r):
    x = [7, 200, 33]
    def frame(name, coded=None, change=None, **more):
        runs = [[low, t(k)] for low, k in units(coded or coded_bytes(x), 8)]
        return Case(name, change(runs) if change else runs, **more)

    def swapped(i, k):                  # one run of the wrong legal length: the halves do not fit
        def change(runs):
            runs[i][1] = t(k)
            return runs
        return change
    ks = [k for _, k in units(coded_bytes(x), 8)]
    for i in range(1, 18):
        yield frame("run %d is %d units" % (i, 3 - ks[i]), change=swapped(i, 3 - ks[i]))
    for cut in (4, 8, 12, 16, 20):      # whole groups are missing before the seal
        yield frame("%d runs missing" % cut, change=lambda runs: runs[:-1 - cut] + runs[-1:])
    for extra in (1, 2, 3):             # or there are some more
        yield frame("%d runs more" % (4 * extra), change=lambda runs: runs[:2 + 4 * extra] + runs[2:])
    yield frame("no payload", coded=[0])
    yield Case("only leader and seal", [(1, t(8)), (0, t(1)), (1, t(12))])
    yield Case("only a seal", [(1, t(12))])
    yield Case("only a spike", [(1, 250)])
    long = [r.randrange(256) for _ in range(33)]
    yield frame("33 bytes", coded=coded_bytes(long))
    long = [r.randrange(256) for _ in range(70)]
    yield frame("70 bytes", coded=coded_bytes(long))
    for ns in (7700, 8050, 10_000, 30_000):
        yield frame("the last run lasts %d" % ns, change=lambda runs: runs[:-1] + [[1, ns]])
    for i in (0, 2, 9, 30, -1):         # a run is broken by a pulse of the other level
        def split(runs, i=i):
            low, ns = runs[i]
            first = max(250, ns // 2 - 125)
            return runs[:i] + [[low, first], [1 - low, 250], [low, max(250, ns - first - 250)]] + (runs[i + 1:] if i >= 0 else [])
        yield frame("run %d is split" % i, change=split)
    for ns in (3000, 12_000, 19_900):   # a long pause inside a message, and a whole message after a bad one
        def paused(runs, ns=ns):
            return runs[:33] + [[0, ns]] + runs[34:]
        yield frame("a pause of %d" % ns, change=paused)
        def twice(runs, ns=ns):
            return runs[:21] + [[0, ns]] + runs
        yield frame("a message %d after a broken one" % ns, change=twice)
        bad = [[low, t(k)] for low, k in units([1, 2, 3], 8)]
        yield frame("a message %d after a bad one" % ns, change=lambda runs, ns=ns: bad + [[0, ns]] + runs)
    yield frame("a pause of 2 ms", wait=2_100_000)


def with_good_ones(bad, t, r):
    """After every damaged message comes a good one, which shows that the state was kept."""
    cases = [good([1, 254, 3], t)]
    for case in bad:
        cases += [case, good([r.randrange(256) for _ in range(r.randint(1, 3))], t, "good after " + case.name)]
    return cases


@pytest.mark.parametrize("mode, phase", [("vary", 5), ("min", 13), ("max", 20)])
@pytest.mark.parametrize("bad", [runs_of_every_kind, every_length, strange])
def test_damage(bad, mode, phase):
    r, t = random.Random(9), clock(mode, 10)
    cases = with_good_ones(list(bad(t, r) if bad is strange else bad(t)), t, r)
    assert trial(cases, phase)[0] == []


@pytest.mark.parametrize("mode, phase", [("min", 7), ("max", 14)])
def test_state(mode, phase):
    """Zeros from power-up, all ones, carries, and the longest messages one after another."""
    t, r = clock(mode, 0), random.Random(11)
    payloads = [[0], [0, 0, 5], [0] * 32, [255] * 32, [255], [1], [255, 1] * 16, [0] * 31, [251] * 31,
                *[[r.randrange(256) for _ in range(n)] for n in (32, 32, 31, 32, 1, 32)]]
    assert trial([good(x, t) for x in payloads], phase)[0] == []


def test_chance():
    """Messages whose first bytes already look like a whole one: the check of a part is right."""
    t, r, cases = clock("min", 0), random.Random(12), []
    while len(cases) < 12:
        x = [r.randrange(256) for _ in range(3)]
        coded = coded_bytes(x)
        if checksum(coded[:2][::-1]) == coded[2] or checksum(coded[:1]) == coded[1]:
            cases.append(good(x, t))
    assert trial(cases, 2)[0] == []


if __name__ == "__main__":
    mode, seed, phase = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    result = trial(forty(mode, seed), phase)[0]
    print("FAIL" if result else "PASS", mode, seed, phase, *result, sep="\n  " if result else " ")
    sys.exit(bool(result))
