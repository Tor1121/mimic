"""Brass Orchard: a requester and a judge, written from the sheet alone.

    MIMIC=/path/to/mimic python3 -m pytest -q test_candidate.py         the short set
    MIMIC=/path/to/mimic python3 test_candidate.py SEED [vary|min|max] [PHASE] [plain|nasty]
    ... with INVENTED_VERILOG=1 the chip's Verilog runs as well

`plain` is 28 good requests and 12 damaged ones with the shortest and the longest message. `nasty` has
a different damage before nearly every good message. MIMIC is found by itself if the repository is
unpacked beside this file or one of the directories above it.
"""
import os
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
ROOT = next((p for p in [Path(os.environ.get("MIMIC", "/nowhere"))] + [d / "mimic" for d in (HERE, *HERE.parents)]
             if (p / "verif/invented/play.py").is_file()), None)
if ROOT is None:
    raise SystemExit("set MIMIC to the unpacked repository")
sys.path.insert(0, str(ROOT / "verif/invented"))
from play import play  # noqa: E402

QUIET, LEAD, SEAL = 20_000, (8, 9), 12
CANDIDATE = HERE / "candidate.py"


# ---------------------------------------------------------------- the sheet

def check(x):
    return sum((a << 1 | a >> 7) ^ j for j, a in enumerate(x)) % 256


def pack(x):
    return x[::-1] + [check(x)]


def groups(bits, p=0):
    """The four runs (mask, k) of every bit."""
    for v in bits:
        yield from ((1 + p, 1), (3, 1 + (v == p)), (1 + v, 1), (0, 1))
        p = v


def bits_of(coded):
    return [b >> i & 1 for b in coded for i in range(7, -1, -1)]


def frame(bits, d):
    return [(1, LEAD[d]), (0, 1), *groups(bits), (2, SEAL)]


def operate(s, x):
    for a in x:
        s[a >> 7] = (s[a >> 7] + 1) % 256
    return [s[0], s[1], x[-1]]


# ---------------------------------------------------------------- damage

def shift_one(r, runs, spans, where, late):
    """One run 100 ns outside its limits."""
    i = r.choice([i for i, (m, k) in enumerate(runs) if where(i, m, k)])
    m, k = runs[i]
    spans[i] = (m, k * 650 + 250 if late else k * 650 - 100)


def damaged(kind, r, x, pick):
    """The spans (mask, ns) of a request that must get silence. Edges of one pin stay 250 ns apart."""
    runs = frame(bits_of(pack(x)), 0)
    if kind == "check":
        coded = pack(x)
        coded[-1] ^= 1 << r.randrange(8)
        runs = frame(bits_of(coded), 0)
    elif kind == "swapped check":               # the check of the bytes in the order of the wire
        while check(x) == check(x[::-1]):
            x = [r.randrange(256) for _ in range(4)]
        runs = frame(bits_of(x[::-1] + [check(x[::-1])]), 0)
    elif kind == "no bytes":
        runs = frame([], 0)
    elif kind == "one byte":
        runs = frame(bits_of([0]), 0)
    elif kind == "33 bytes":
        runs = frame(bits_of(pack([r.randrange(256) for _ in range(33)])), 0)
    elif kind == "a bit too many":
        runs = frame(bits_of(pack(x)) + [r.randrange(2)] * r.randint(1, 7), 0)
    elif kind == "a bit too few":
        runs = frame(bits_of(pack(x))[:-r.randint(1, 7)], 0)
    elif kind == "answer leader":
        runs[0] = (1, 9)
    elif kind == "leader mask":
        runs[0] = (r.choice((2, 3)), 8)
    elif kind == "no gap":
        del runs[1]
    elif kind == "seal mask":
        runs[-1] = (r.choice((1, 3)), SEAL)
    elif kind == "wrong k":                     # mask 3 says "the same" where the value changes, or the reverse
        i = r.choice([i for i, (m, k) in enumerate(runs) if m == 3])
        runs[i] = (3, 3 - runs[i][1])
    elif kind == "k of 3":
        i = r.choice([i for i, (m, k) in enumerate(runs) if m == 3])
        runs[i] = (3, 3)
    elif kind == "wrong mask":
        i = r.choice([i for i, (m, k) in enumerate(runs) if i > 1 and m in (1, 2) and k == 1])
        runs[i] = (3 - runs[i][0], 1)
    elif kind == "lost run":
        del runs[r.randrange(2, len(runs) - 1)]
        runs = [run for i, run in enumerate(runs) if not i or run[0] != runs[i - 1][0]]
    elif kind == "cut":                         # breaks off, released from any mask
        n = r.randrange(1, len(runs))
        while not runs[n - 1][0]:
            n -= 1
        runs = runs[:max(n, 1)]
    elif kind == "cut before the seal":
        runs = runs[:-2]
    spans = [(m, pick(k * 650, k * 650 + 150)) for m, k in runs]
    last = len(runs) - 1
    if kind == "leader early":
        spans[0] = (1, 5100)
    elif kind == "leader late":
        spans[0] = (1, 5450)
    elif kind == "leader only":
        spans = [(1, pick(300, 3000))]
    elif kind == "seal early":
        spans[-1] = (2, 7700)
    elif kind == "seal late":
        spans[-1] = (2, 8050)
    elif kind == "seal very late":
        spans[-1] = (2, r.randint(9000, 40000))
    elif kind in ("short run", "long run"):
        want = r.choice((0, 1, 2, 3))
        shift_one(r, runs, spans, lambda i, m, k: 0 < i < last and m == want and (k == 1 or m == 3), kind == "long run")
    elif kind == "odd run":                     # any length that no run may have
        i = r.randrange(1, last)
        spans[i] = (runs[i][0], r.choice((r.randint(250, 550), r.randint(900, 1200), r.randint(1550, 5100),
                                          r.randint(8050, 19_900))))
    elif kind == "gap early":
        spans[1] = (0, 550)
    elif kind == "gap late":
        spans[1] = (0, 900)
    elif kind == "last idle late":
        spans[-2] = (0, 900)
    elif kind == "flash":                       # a mask 3 or 0 of 100 to 240 ns, as if one pin came late
        i = r.choice([i for i, (m, k) in enumerate(runs) if 1 < i < last and m in (0, 3)
                      and runs[i - 1][0] != runs[i + 1][0]])
        spans[i] = (runs[i][0], r.randint(100, 240))
    elif kind == "pulse":                       # one pin flips for 250 ns or more inside a run
        i = r.choice([i for i, (m, k) in enumerate(runs) if k == 1 and i > 1] + [0, last] * 20)
        m, ns = spans[i]
        a = r.randint(255, ns - 505) if ns > 1000 else 255
        w = 250 if ns < 1000 else r.randint(250, ns - a - 250)
        rest = max(ns - a - w, 250)
        spans[i:i + 1] = [(m, a), (m ^ r.choice((1, 2)), w), (m, rest)]
    elif kind == "broken seal":                 # the right total, but other masks in between
        cuts = sorted(r.sample(range(1, 24), r.randint(1, 4)))      # places 312 ns apart
        a = [0] + [n * 312 for n in cuts] + [spans[-1][1]]
        masks = [2]
        while len(masks) < len(cuts) + 1:
            masks.append(r.choice([m for m in (0, 1, 2, 3) if m != masks[-1]]))
        spans[-1:] = [(m, y - x) for m, x, y in zip(masks, a, a[1:])]
        if not masks[-1]:
            spans[-1:] = [(3, spans[-1][1])] if masks[-2] != 3 else [(1, spans[-1][1])]
    elif kind == "pause inside":                # nearly long enough for a new start
        i = r.choice([i for i, (m, k) in enumerate(runs) if not m])
        spans[i] = (0, r.choice((1000, 5000, 19_900)))
    elif kind == "seal leaves to 3":
        spans += [(r.choice((1, 3)), 700)]
    elif kind == "seal first":                  # closed by an early seal: what follows is ignored
        spans[2:2] = [(2, pick(7800, 7950)), (0, pick(650, 800))]
    elif kind == "stale start":                 # a good message only 19.9 us after a bad one
        spans = [(1, 700), (0, 19_900)] + spans
    joined = []                                 # neighbours with the same mask are one run on the wires
    for m, ns in spans:
        if joined and joined[-1][0] == m:
            ns += joined.pop()[1]
        joined.append((m, ns))
    return joined


KINDS = ("check|swapped check|no bytes|one byte|33 bytes|a bit too many|a bit too few|answer leader|leader mask|no gap|"
         "seal mask|wrong k|k of 3|wrong mask|lost run|cut|cut before the seal|leader early|leader late|leader only|"
         "seal early|seal late|seal very late|short run|long run|odd run|gap early|gap late|last idle late|flash|pulse|"
         "broken seal|pause inside|seal leaves to 3|seal first|stale start|too soon").split("|")


def read(spans, d):
    """The payload of a frame, or None: every rule of the sheet, for the requester and to test the tests."""
    fits = lambda span, m, k: span[0] == m and k * 650 <= span[1] <= k * 650 + 150
    if len(spans) < 3 or not (fits(spans[0], 1, LEAD[d]) and fits(spans[1], 0, 1) and fits(spans[-1], 2, SEAL)):
        return None
    body, bits, p = spans[2:-1], [], 0
    if len(body) % 32:
        return None
    for i in range(0, len(body), 4):
        v = body[i + 2][0] - 1
        if v not in (0, 1) or not all(map(lambda s, want: fits(s, *want), body[i:i + 4], groups([v], p))):
            return None
        bits.append(v)
        p = v
    coded = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    if not 2 <= len(coded) <= 33:
        return None
    x = coded[-2::-1]
    return x if check(x) == coded[-1] else None


def closed(spans):
    """The frame up to the first release to idle from the exact seal."""
    for i, (m, ns) in enumerate(spans):
        if m == 2 and 7800 <= ns <= 7950 and (i + 1 == len(spans) or not spans[i + 1][0]):
            return spans[:i + 1]
    return spans


# ---------------------------------------------------------------- the requester

class Requester:
    """Sends each request as soon as the wires were idle for 20 us, or up to `wait` later. The kind
    "too soon" is a perfect message that begins after 19.9 us: it belongs to the turn before."""

    def __init__(self, seed, mode="vary", plan="plain", wait=0):
        r = self.r = random.Random(seed)
        self.wait = wait
        pick = {"vary": r.randint, "min": min, "max": max}[mode]
        self.cases, s = [], [0, 0]
        for kind, x in PLANS[plan](r):
            if kind == "ok":
                spans = [(m, pick(k * 650, k * 650 + 150)) for m, k in frame(bits_of(pack(x)), 0)]
                assert read(spans, 0) == x
                y = operate(s, x)
            else:
                spans, y = damaged(kind, r, x, pick), None
                while kind != "too soon" and read(closed(spans), 0) is not None:    # by chance still good
                    spans = damaged(kind, r, x, pick)
            self.cases.append((kind, spans, y))
        self.todo, self.queue, self.low, self.sent, self.bus = list(self.cases), [], 0, [], 0
        self.next = QUIET

    def step(self, now, changes, wake):
        drive = {}
        for wire, level in changes.items():
            self.bus = self.bus & ~(1 << "AB".index(wire)) | (not level) << "AB".index(wire)
        if wake and now == self.next:
            if not self.queue:
                _, spans, _ = self.todo.pop(0)
                at = now
                for m, ns in spans:
                    self.queue.append((at, m))
                    at += ns
                self.queue.append((at, 0))
                self.sent.append((now, at))
            _, mask = self.queue.pop(0)
            drive = {w: 0 if mask >> i & 1 else None for i, w in enumerate("AB") if (mask ^ self.low) >> i & 1}
            self.low = mask
            self.next = self.queue[0][0] if self.queue else None
        if changes and not self.queue:
            soon = self.todo and self.todo[0][0] == "too soon"
            self.next = None if self.bus or not self.todo else now + (
                QUIET - 100 if soon else QUIET + self.r.randint(0, self.wait))
        return drive, self.next


def plain(r):
    kinds = ["ok"] * 40
    for i, kind in zip(r.sample([i for i in range(40) if i not in (0, 1, 3, 12, 39)], 12),
                       ("check", "answer leader", "cut", "short run", "long run", "gap late") * 2):
        kinds[i] = kind
    for i, kind in enumerate(kinds):
        n = {0: 1, 1: 2, 3: 32, 12: 16}.get(i, r.randint(1, 7))
        yield kind, [r.randrange(256) for _ in range(n)] if i else [0x35]


def nasty(r):
    kinds = KINDS[:]
    r.shuffle(kinds)
    kinds.sort(key=lambda kind: kind == "too soon")             # not the first: that one begins at 20 us
    for kind in kinds:
        yield kind, [r.randrange(256) for _ in range(r.randint(1, 4))]
        if r.randrange(4):
            yield "ok", [r.choice((0, 255, 0x55, 0xAA, r.randrange(256))) for _ in range(r.randint(1, 4))]
    yield "ok", [r.randrange(256) for _ in range(32)]


def limits(r):
    """Every length once, with bytes that change every group, none, or as they come."""
    for n in r.sample(range(1, 33), 32):
        a = r.choice((0, 255, 0x55, 0xAA, None))
        yield "ok", [r.randrange(256) if a is None else a for _ in range(n)]


def example(r):
    yield "ok", [0x35]


PLANS = dict(plain=plain, nasty=nasty, limits=limits, example=example)


# ---------------------------------------------------------------- the judge

def judge(requester, trace, end):
    """Only the wires count. Returns (delays, durations) seen in the answers."""
    delays, seen = [], set()
    last = {}
    for at, changes in trace:
        for w in changes:
            assert at - last.get(w, -250) >= 250, "edges of one pin too close at %d" % at
            last[w] = at
    starts = [a for a, _ in requester.sent] + [end + 1]
    assert len(requester.sent) == len(requester.cases), "requests were not sent"
    for i, ((kind, spans, y), (a, b)) in enumerate(zip(requester.cases, requester.sent)):
        what = "request %d (%s)" % (i, kind)
        level, points = {"A": 1, "B": 1}, []
        for at, changes in trace:
            if a <= at < starts[i + 1]:
                level.update(changes)
                points.append((at, level["A"], level["B"]))
        mine = []
        at = a
        for m, ns in spans:
            mine.append((at, int(not m & 1), int(not m & 2)))
            at += ns
        mine.append((at, 1, 1))
        assert points[:len(mine)] == mine, what + ": somebody drove a wire during the request"
        rest = points[len(mine):]
        if y is None:
            assert not rest, what + ": must be silent"
            continue
        assert rest, what + ": no answer"
        delay = rest[0][0] - b
        assert 4000 <= delay <= 12000, what + ": answer after %d" % delay
        got = [((not hi_b) + 2 * (not hi_a), rest[j + 1][0] - t) for j, (t, hi_a, hi_b) in enumerate(rest[:-1])]
        want = frame(bits_of(pack(y)), 1)
        assert [m for m, _ in got] == [m for m, _ in want], what + ": wrong masks"
        for (m, ns), (_, k) in zip(got, want):
            assert k * 650 <= ns <= k * 650 + 150, what + ": mask %d for %d" % (m, ns)
            seen.add((k, ns))
        assert rest[-1][1:] == (1, 1) and read(got, 1) == y, what
        delays.append(delay)
    return delays, seen


def run(seed, mode="vary", phase=0, plan="plain", wait=0):
    requester = Requester(seed, mode, plan, wait)
    trace, end = play(requester, CANDIDATE, "AB", phase)
    return judge(requester, trace, end)


def test_the_sheet():
    """The worked exchange: the requester's own edges and the answer's masks."""
    assert pack([0x35]) == [0x35, 0x6A] and pack([1, 0, 0x35]) == [0x35, 0, 1, 0x6B]
    spans = [(m, k * 650) for m, k in frame(bits_of([0x35, 0x6A]), 0)]
    assert 20_000 + sum(ns for _, ns in spans) == 77_850
    assert sum(k * 650 for _, k in frame(bits_of([0x35, 0, 1, 0x6B]), 1)) == 191_700 - 81_850
    run(0, "min", 0, "example")


def test_damage_is_damage():
    """Every damaged request is refused by the rules of the sheet, and keeps the pin spacing."""
    for seed in range(200):
        r = random.Random(seed)
        for kind in KINDS:
            spans = damaged(kind, r, [r.randrange(256) for _ in range(3)], r.randint)
            assert all(m != n for (m, _), (n, _) in zip(spans, spans[1:])), kind
            at, old, last = 1000, 0, [0, 0]
            for m, ns in spans + [(0, 0)]:
                for i in (0, 1):
                    if (m ^ old) >> i & 1:
                        assert at - last[i] >= 250, (kind, spans)
                        last[i] = at
                at, old = at + ns, m


def test_varying():
    run(1, "vary", 7)


def test_shortest():
    run(2, "min", 14)


def test_longest():
    run(3, "max", 20)


def test_every_damage():
    run(4, "vary", 0, "nasty")


def test_every_length():
    run(5, "vary", 7, "limits", 3000)


if __name__ == "__main__":
    args = sys.argv[1:] + ["", "", "", ""]
    delays, seen = run(int(args[0] or 1), args[1] or "vary", int(args[2] or 0), args[3] or "plain")
    print("PASS", *args[:4], "%d answers, delay %d to %d ns" % (len(delays), min(delays), max(delays)),
          {k: (min(n for q, n in seen if q == k), max(n for q, n in seen if q == k)) for k in {q for q, _ in seen}})
