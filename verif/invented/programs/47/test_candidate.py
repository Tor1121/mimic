"""Osprey: my own test. A requester written from the sheet, played against candidate.py.

    python3 test_candidate.py REPOSITORY [--seed N] [--mode vary|min|max] [--phase NS] [--count N] [--all]

REPOSITORY is the unpacked chip repository (the directory with verif/ and sw/). INVENTED_VERILOG=1
runs the Verilog as well. The requester sends good, repaired and damaged requests, judges every
answer to the nanosecond, returns the receipt (sometimes a wrong one, a late one or none) and keeps
the state the sheet asks for. Nothing is taken from the candidate.
"""
import argparse
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LEAD, SEAL, QUIET = (1, 2, 4), (5, 10, 9), 22000


# ---- the sheet: bytes ---------------------------------------------------
def pack(x, d, wrong=0):
    c = 5 + 41 * d
    for a in x:
        c = ((c * 9) ^ (a * 7) ^ (c >> 3)) & 255
    return x[1::2] + [c ^ wrong] + x[::2]


def runs_of(b, p, j, d):
    r = (p // 64 + j + d) & 3
    t = format(b ^ (r * 85), "08b")
    w = []
    while len(t) >= 3:
        i = next(i for i, v in enumerate(["0", "10", "110", "111"]) if t.startswith(v))
        w.append((1 + i + 4 * (len(w) % 2), 1 + len(t) % 3))
        t = t[[1, 2, 3, 3][i]:]
    w.append((12 + len(t), int("1" + t, 2) - len(t) // 2))
    return w


def records_of(coded, d):
    p, out = 0, []
    for j, b in enumerate(coded):
        out.append(runs_of(b, p, j, d))
        p = b
    return out


def apply(x, s):
    y, s = [], list(s)
    for a in x:
        i = (a + s[-1]) % 4
        v = s[i]
        s[i] = (v ^ a) + (v & a) // 2
        y.append((s[i] + a) & 255)
    return y, s


def receipt_of(x, y):
    return [(y[0] ^ ((x[0] + x[-1]) & 255)) % 256]


def commit(s, z):
    k = z[0] % len(s)
    s = s[k:] + s[:k]
    s[0] ^= z[0]
    return s


# ---- the sheet: a strict receiver of (mask, ns) from the first fall to the closing release
def decode(spans, d, x=None):
    def units(ns, u):
        return next((k for k in range(1, 10) if k * u <= ns <= k * u + 55), 0)
    if len(spans) < 5 or spans[0][0] != LEAD[d] or not 3600 <= spans[0][1] <= 3719:
        return None
    if spans[-1][0] != SEAL[d] or not 4200 <= spans[-1][1] <= 4290:
        return None
    u = spans[0][1] // 12
    if spans[1][0] != 0 or units(spans[1][1], u) != 2:
        return None
    kept, w = [], []
    for m, ns in spans[2:-1]:
        k = units(ns, u)
        if m == 0:
            return None
        if m != 15:
            w.append((m, k))
            continue
        if not w or k < 7 or (d and k != 7) or len(kept) < k - 7:
            return None
        if k > 7:
            del kept[7 - k:]
        kept.append(w)
        w = []
    if w or not 2 <= len(kept) <= 33:
        return None
    coded, p = [], 0
    for j, w in enumerate(kept):
        if d == 1:
            h = (x[-1] ^ x[j % len(x)]) + len(x)
            w = [(1 + (m - 1 - h) % 14, k) for m, k in w]
        found = [b for b in range(256) if runs_of(b, p, j, d) == w]
        if len(found) != 1:
            return None
        p = found[0]
        coded.append(p)
    n = len(coded) - 1
    data = [0] * n
    data[1::2], data[::2] = coded[:n // 2], coded[n // 2 + 1:]
    return data if pack(data, d) == coded and (d < 2 or n == 1) else None


# ---- frames, good and damaged -------------------------------------------
def frame(records, d, pick, leader=None):
    """records: [(runs, delimiter)]; a run's second number is units, or ns from 100 on."""
    long = leader or pick(3600, 3719)
    u = min(309, max(300, long // 12))
    spans = [(LEAD[d], long), (0, pick(2 * u, 2 * u + 55))]
    for w, k in records:
        for m, n in w + [(15, k)]:
            spans.append((m, n if n >= 100 else pick(n * u, n * u + 55)))
    return spans + [(SEAL[d], pick(4200, 4290))]


def illegal(r):
    """A width at least 100 ns away from every number of units, whatever the leader, and from the
    leader and the closing mask."""
    bands = [(300 * k, 309 * k + 55) for k in range(1, 10)] + [(3600, 3719), (4200, 4290)]
    while True:
        ns = r.choice([r.randrange(200, 5000), r.choice([200, 464, 773, 1082, 1500 - 100, 3100, 5000])])
        if all(ns <= a - 100 or ns >= b + 100 for a, b in bands):
            return ns


def damage(w, r):
    """The runs of one record, spoiled."""
    w = list(w)
    i, how = r.randrange(len(w)), r.randrange(4)
    if how == 0:
        w[i] = (w[i][0], illegal(r))
    elif how == 1:                              # another mask
        beside = {m for m, _ in w[max(0, i - 1):i + 2]}
        w[i] = (r.choice([m for m in range(1, 15) if m not in beside]), w[i][1])
    elif how == 2:                              # another number of units
        w[i] = (w[i][0], w[i][1] % 6 + 1)
    else:                                       # broken off
        w = w[:r.randrange(1, len(w))] if len(w) > 1 else [(w[0][0], illegal(r))]
    return w


BAD = ["check", "unknown", "short", "timing", "target", "target2", "delimiter", "mask", "idle", "empty", "gap", "close",
       "width", "extra"]


def request_spans(kind, x, r, pick):
    records = [(w, 7) for w in records_of(pack(x, 0, r.randrange(1, 256) if kind == "check" else 0), 0)]
    if kind == "repair":
        out = []
        for w, _ in records:
            how = r.randrange(4)
            if how == 1:                        # a damaged record, taken back
                out += [(damage(w, r), 7), (w, 8)]
            elif how == 2:                      # two of them
                out += [(damage(w, r), 7), (damage(w, r), 7), (w, 9)]
            elif how == 3 and out:              # the right one before is taken back and sent again
                out += [(damage(w, r), 7), (damage(w, r), 8), (damage(w, r), 8), (damage(w, r), 7), (w, 9)]
            else:
                out.append((w, 7))
        records = out
    i = r.randrange(len(records))
    if kind == "timing":
        w = list(records[0][0])
        w[0] = (w[0][0], illegal(r))
        records[0] = (w, 7)
    if kind == "target":
        records[0] = (records[0][0], r.choice([8, 9]))
    if kind == "target2":
        records[1] = (records[1][0], 9)
    if kind == "delimiter":
        records[i] = (records[i][0], illegal(r))
    if kind in ("mask", "width"):
        old = records[i][0]
        w = list(old)
        while w == old:
            j = r.randrange(len(old))
            if kind == "mask":
                w = list(old)
                beside = {m for m, _ in w[max(0, j - 1):j + 2]}
                w[j] = (r.choice([m for m in range(1, 15) if m not in beside]), w[j][1])
            else:
                w = list(old)
                w[j] = (w[j][0], r.randrange(1, 7))
        records[i] = (w, 7)
    if kind == "extra":                         # one more run after a complete record
        records[i] = (records[i][0] + [(r.randrange(1, 12), 1)], 7)
    spans = frame(records, 0, pick)
    if kind == "unknown":
        spans[0] = r.choice([(1, 3400), (1, 3900), (1, 4400), (2, 3650), (4, 3650), (3, 3650)])
    if kind == "short":
        spans = spans[:r.randrange(1, len(spans) - 1)]
        while spans[-1][0] == 0:
            spans.pop()
    if kind == "idle":
        j = r.randrange(3, len(spans))
        spans[j:j] = [(0, r.choice([310, 620, 1500]))]
    if kind == "empty":                         # a delimiter with nothing before it
        spans[2:2] = [(15, spans[0][1] // 12 * 7 + 20)]
    if kind == "gap":
        spans[1] = (0, r.choice([200, 330, 480, 800, 940]))
    if kind == "close":
        spans[-1] = r.choice([(5, 4080), (5, 4400), (9, 4250), (10, 4250), (4, 4250)])
    clean = [spans[0]]
    for m, ns in spans[1:]:                     # equal neighbours are one run
        if m == clean[-1][0]:
            clean[-1] = (m, clean[-1][1] + ns)
        else:
            clean.append((m, ns))
    return clean


PRINTED = """
22000/A 25600/- 26200/ABC 26680/CD 28180/ABCD 30280/C 31180/AC 32080/AB 32680/ACD
33580/ABCD 35680/A 36580/AC 37180/B 37480/AC 38080/B 38380/ACD 39280/ABCD 41980/C
42880/AC 43780/AB 44380/ACD 45280/ABCD 47380/AC 51580/-

53030/B 56630/- 57230/C 58130/BC 59030/B 59630/AD 59930/ACD 60230/ABCD 62330/B
63230/D 63830/AC 64430/BCD 65330/ABCD 67430/BD 71630/-

72430/C 76030/- 76630/A 77530/D 78130/A 78730/ABC 79030/CD 79330/ABCD 81430/B
82330/ABC 82630/B 82930/ACD 83830/ABCD 85930/AD 90130/-
"""


def example():
    """The sheet's worked exchange, read by this file's receiver."""
    found = []
    for d, text in enumerate(PRINTED.strip().split("\n\n")):
        marks = [m.split("/") for m in text.split()]
        spans = [(sum(1 << "ABCD".index(w) for w in pins if w != "-"), int(after[0]) - int(at))
                 for (at, pins), after in zip(marks, marks[1:])]
        found.append(decode(spans, d, [0xB8]))
    y, s = apply([0xB8], [2, 5, 9, 11])
    z = receipt_of([0xB8], y)
    assert found == [[0xB8], y, z] == [[0xB8], [0x6F], [0x1F]] and s == [2, 5, 9, 183]
    assert commit(s, z) == [168, 2, 5, 9]


class Wrong(AssertionError):
    pass


class Requester:
    """An endpoint as INTERFACE.txt describes it."""

    def __init__(self, seed, mode="vary", count=40, only=None):
        r = self.r = random.Random(seed)
        self.pick = {"min": lambda a, b: a, "max": lambda a, b: b, "vary": random.Random(seed ^ 99).randint}[mode]
        kinds = ["ok"] * count
        for i in r.sample(range(1, count), count * 12 // 40):
            kinds[i] = r.choice(BAD)
        for i in range(count):
            if kinds[i] == "ok" and r.random() < 0.35:
                kinds[i] = "repair"
        self.cases = []
        for i, kind in enumerate(kinds):
            kind = only[i % len(only)] if only else kind
            n = {0: 1, 1: 2, 3: 32, 6: 31, 12: 16}.get(i) or r.randint(1, 7)
            self.cases.append((kind, [r.randrange(256) for _ in range(n)]))
        self.state, self.index, self.answers, self.silent = [2, 5, 9, 11], 0, 0, 0
        self.queue, self.mask, self.bus, self.last = [], 0, 0, 0
        self.next, self.stage, self.earlier = QUIET, "pause", {}
        self.delays = []
        self.long = self.r.randrange(2, count)      # one pause of 3 ms: the bench stops the clock in it

    def plan(self, t, spans):
        for m, ns in spans:
            self.queue.append((t, m))
            t += ns
        self.queue.append((t, 0))
        self.next = self.queue[0][0]

    def begin(self, t):
        self.kind, x = self.cases[self.index]
        self.index += 1
        while True:                             # no wire twice within 250 ns, also when damaged
            spans = request_spans(self.kind, x, self.r, self.pick)
            masks = [0] + [m for m, _ in spans] + [0]
            if all(ns >= 250 or not (a ^ b) & (b ^ c) for a, b, c, ns in
                   zip(masks, masks[1:], masks[2:], [ns for _, ns in spans])):
                break
        self.x = decode(spans, 0)               # what an observer reads, not what was meant
        if (self.x is None) != (self.kind in BAD):
            raise Wrong("the test itself: %s reads %s" % (self.kind, self.x))
        self.stage, self.spans = "request", []
        self.plan(t, spans)

    def step(self, now, changes, wake):
        for w, v in changes.items():
            if now - self.earlier.get(w, -250) < 250:
                raise Wrong("%s changes twice within 250 ns at %d" % (w, now))
            self.earlier[w] = now
        old = self.bus
        for w, v in changes.items():
            bit = 1 << "ABCD".index(w)
            self.bus = self.bus & ~bit if v else self.bus | bit
        drive = {}
        if wake and self.next == now:
            self.next = None
            if not self.queue:
                self.quiet(now)
            if self.queue:
                _, m = self.queue.pop(0)
                drive = {"ABCD"[i]: 0 if m >> i & 1 else None for i in range(4) if (m ^ self.mask) >> i & 1}
                self.mask = m
                self.next = self.queue[0][0] if self.queue else None
                if not self.queue:
                    self.end = now
        elif changes:
            self.edge(now, old)
            self.last = now
        return drive, self.next

    def quiet(self, now):
        """22000 ns or more without a change."""
        if self.stage == "answer" and self.x is not None:
            raise Wrong("request %d (%s): no complete answer" % (self.index, self.kind))
        if self.stage == "answer":
            self.silent += 1
        if self.index < len(self.cases):
            self.begin(now)

    def edge(self, now, old):
        if self.queue:
            return
        if self.stage in ("request", "receipt") and now == self.end:
            self.stage = "answer" if self.stage == "request" else "over"
            self.spans = []
        elif self.stage == "answer":
            self.listen(now, old)
        elif self.stage == "over":
            raise Wrong("a change after the exchange at %d" % now)
        if not self.bus and not self.queue and self.next is None:
            self.next = now + QUIET + self.r.choice([0, 0, 0, 0, 1, self.r.randrange(200000), self.r.randrange(30000)])
            if self.index == self.long:
                self.next, self.long = now + 3000000, None
        elif self.bus:
            self.next = None

    def listen(self, now, old):
        if self.x is None:
            raise Wrong("request %d (%s) at %d must get silence" % (self.index, self.kind, now))
        if old == 0 and not self.spans and now > self.end and self.last == self.end:
            late = 100 * (self.x[-1] % 6)
            self.delays.append(now - self.end)
            if not 1050 + late <= now - self.end <= 12000 + late:
                raise Wrong("answer after %d ns" % (now - self.end))
            self.spans = [None]
            return
        self.spans.append((old, now - self.last))
        if self.bus or old != SEAL[1] or not 4200 <= now - self.last <= 4290:
            return
        y, self.state = apply(self.x, self.state)
        got = decode(self.spans[1:], 1, self.x)
        if got != y:
            raise Wrong("request %d (%s): answer %s instead of %s, %s" % (self.index, self.kind, got, y, self.spans[1:]))
        self.answers += 1
        z = receipt_of(self.x, y)
        how = self.r.choice(["good"] * 9 + ["none", "value", "late", "early", "timing", "leader"])
        if how == "none":
            self.stage = "over"
            return
        if how == "good":
            self.state = commit(self.state, z)
        records = [(w, 7) for w in records_of(pack([z[0] ^ (how == "value")], 2), 2)]
        spans = frame(records, 2, self.pick)
        if how == "timing":
            spans[2] = (spans[2][0], max(250, illegal(self.r)))
        if how == "leader":
            spans[0] = (4, 3900)
        self.stage = "receipt"
        self.plan(now + {"late": 12600, "early": 690}.get(how, self.pick(800, 12400)), spans)


def trial(play, seed, mode="vary", phase=0, count=40, only=None):
    requester = Requester(seed, mode, count, only)
    trace, _ = play(requester, HERE / "candidate.py", "ABCD", phase)
    if requester.index != count or requester.stage == "answer" and requester.x is not None:
        raise Wrong("the run ended at request %d" % requester.index)
    return "%d answers, %d silences, %d events, answers after %d to %d ns" % (
        requester.answers, count - requester.answers, len(trace), min(requester.delays), max(requester.delays))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("repository", type=Path)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--mode", default="vary")
    parser.add_argument("--phase", type=int, default=0)
    parser.add_argument("--count", type=int, default=40)
    parser.add_argument("--only", help="kinds of request, with commas")
    parser.add_argument("--all", action="store_true", help="three modes at the phases 0, 7, 14 and 20")
    a = parser.parse_args()
    example()
    sys.path.insert(0, str(a.repository / "verif" / "invented"))
    from play import play
    runs = [(a.seed, a.mode, a.phase)]
    if a.all:
        runs = [(a.seed + 10 * i + j, mode, phase) for i, mode in enumerate(("vary", "min", "max"))
                for j, phase in enumerate((0, 7, 14, 20))]
    failed = 0
    for seed, mode, phase in runs:
        try:
            text = "PASS  " + trial(play, seed, mode, phase, a.count, a.only and a.only.split(","))
        except Wrong as error:
            text, failed = "FAIL  %s" % error, failed + 1
        print("seed %d %s phase %d: %s" % (seed, mode, phase, text), flush=True)
    return failed > 0


if __name__ == "__main__":
    sys.exit(main())
