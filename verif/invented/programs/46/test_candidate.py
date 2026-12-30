"""Test of candidate.py, which must be in the same directory. The requester and the judge were written from the sheet.

    python3 test_candidate.py REPOSITORY [example|forty|rough|long|limits|all] [SEED ...]

REPOSITORY is the unpacked mimic directory. INVENTED_VERILOG=1 runs the chip's Verilog too.

    example     the worked exchange of the sheet, and that the code here agrees with it
    forty       for each seed five runs of 40 requests as BRIEF.md describes them, at the phases 0, 7, 14, 20, 3
    rough       every kind of damage, each followed by a good request with many repairs, and damaged receipts
    long        32 bytes at a time with the shortest and the longest records, and many repairs
    limits      each duration at its two limits (must be answered) and 100 ns outside (reported: see REPORT.md)

`Requester` sends a list of cases and answers a right answer with its receipt. `judge` sees only the trace.
"""
from pathlib import Path
import random
import sys

WIRES = "ABCD"
IDLE = 22000
LEAD, CLOSE = (1, 2, 4), (5, 10, 9)


# ------------------------------------------------------------------ the sheet
def runs_of(u):
    return [(1 + u % 3, 1 + u % 5), (4 + u % 7, 1 + (u % 11) // 2), (11 + u % 11 % 2, 1 + (u // 33) % 4)]


W_TO_U = {tuple(runs_of(u)): u for u in range(256)}
assert len(W_TO_U) == 256


def check(x, d):
    c = 129 ^ d
    for j, a in enumerate(x):
        c = (c * 37 + (a ^ j) * 19 + c // 16) % 251
    return c


def shift(w, h):
    return [(1 + (m - 1 + h) % 14, k) for m, k in w]


def body(coded, d, x=None):
    """One W for each coded byte, x: the request, for an answer."""
    out, p = [], 0
    for j, b in enumerate(coded):
        w = runs_of((b + 57 * ((p + j * 3 + d) % 4)) & 255)
        out.append(shift(w, x[j % len(x)] * (2 * j + 1)) if x else w)
        p = b
    return out


def frame(records, d, pick, lead=None, close=None, gap=None, first=None):
    """records: (W, k of the delimiter); a run may carry its time as a third number. Gives (mask, ns)."""
    lead = lead or pick(3600, 3719)
    unit = min(max(lead, 3600), 3719) // 12

    def run(m, k, ns=None):
        return m, ns if ns is not None else pick(k * unit, k * unit + 55)
    out = [(LEAD[d] if first is None else first, lead), run(0, 2, gap)]
    for w, k in records:
        out += [run(*r) for r in w] + [run(15, k) if isinstance(k, int) else run(15, *k)]
    if close != "none":
        out.append((CLOSE[d], close or pick(4200, 4290)))
    return out


def decode(spans, d, x=None):
    """The payload of a frame of (mask, ns), or None. Exact limits."""
    if len(spans) < 4 or spans[0][0] != LEAD[d] or not 3600 <= spans[0][1] <= 3719:
        return None
    if spans[-1][0] != CLOSE[d] or not 4200 <= spans[-1][1] <= 4290:
        return None
    unit = spans[0][1] // 12

    def units(ns):
        return next((k for k in range(1, 10) if k * unit <= ns <= k * unit + 55), None)
    if spans[1][0] or units(spans[1][1]) != 2:
        return None
    records, w = [], []
    for m, ns in spans[2:-1]:
        if m == 0:
            return None
        if m != 15:
            w.append((m, units(ns)))
            continue
        k = units(ns)
        if not w or k not in ((7, 8, 9) if d == 0 else (7,)) or len(records) < {7: 0, 8: 1, 9: 2}[k]:
            return None
        if k == 7:
            records.append(w)
        else:
            records[{8: -1, 9: -2}[k]] = w
        w = []
    if w or not 2 <= len(records) <= 33:
        return None
    coded, p = [], 0
    for j, w in enumerate(records):
        if d == 1:
            w = shift(w, -x[j % len(x)] * (2 * j + 1))
        u = W_TO_U.get(tuple(w))
        if u is None:
            return None
        p = (u - 57 * ((p + j * 3 + d) % 4)) & 255
        coded.append(p)
    return coded[1:] if check(coded[1:], d) == coded[0] else None


class State:
    def __init__(self):
        self.s = [7, 2, 1]

    def request(self, x):
        y = []
        for a in x:
            u = a * self.s[0] + self.s[1]
            y.append((u ^ self.s[2]) & 255)
            self.s = [(self.s[0] + 2 * a) & 255, u >> 8, a]
        return y, [(11 * x[-1] + y[0] - y[-1]) % 256]

    def receipt(self, z):
        k = z[0] % 3
        self.s = self.s[k:] + self.s[:k]
        self.s[0] ^= z[0]


# ------------------------------------------------------------------ the requester
class Requester:
    """cases: dict(spans=..., idle=..., reply=None or f(z) -> (delay, spans) or None). A receipt is made
    from `pick` unless the case says otherwise."""

    def __init__(self, cases, pick):
        self.cases, self.pick = list(cases), pick
        self.queue, self.drive, self.bus = [], 0, 0
        self.last = 0
        self.state = State()
        self.heard = None           # spans of the answer while it comes
        self.at = None              # when the next request starts
        self.index = -1
        self.sent = []              # (kind, payload) of what was understood, for information
        self.plan(0)

    def plan(self, now):
        self.at = None
        if self.index + 1 < len(self.cases):
            self.at = now + (self.cases[self.index + 1].get("idle") or IDLE)

    def put(self, t, spans):
        old = 0
        for m, ns in spans + [(0, 0)]:
            if m != old:
                self.queue.append((t, m))
            old, t = m, t + ns

    def step(self, now, changes, wake):
        out = {}
        if changes:
            before = self.bus
            for w, v in changes.items():
                bit = 1 << WIRES.index(w)
                self.bus = self.bus & ~bit if v else self.bus | bit
            if not self.queue:
                if self.heard is not None:
                    self.heard.append((before, now - self.last))
                    if self.bus == 0 and len(self.heard) > 1 and before == 10 and 4200 <= self.heard[-1][1] <= 4290:
                        self.answered(now)
                if self.bus:
                    self.at = None
                elif not self.queue:
                    self.plan(now)
            self.last = now
        if wake and not self.queue and self.at == now:
            self.index += 1
            self.put(now, self.cases[self.index]["spans"])
            self.at = self.heard = None
        if wake and self.queue and self.queue[0][0] == now:
            _, m = self.queue.pop(0)
            diff, self.drive = self.drive ^ m, m
            out = {w: 0 if m >> i & 1 else None for i, w in enumerate(WIRES) if diff >> i & 1}
            if not self.queue:
                self.finished(now)
        return out, self.queue[0][0] if self.queue else self.at

    def finished(self, now):
        case = self.cases[self.index]
        if case.get("receipt_sent"):
            delay, spans = case["receipt_sent"]
            if 800 <= delay <= 12400 and decode(spans, 2) == self.want:
                self.state.receipt(self.want)
            case["receipt_sent"] = None
            return
        x = heard(case)
        self.want = None
        if x is not None:
            self.x = x
            self.y, self.want = self.state.request(x)
            self.heard = []

    def answered(self, now):
        y = decode(self.heard[1:], 1, self.x)
        self.heard = None
        if y != self.y:
            self.want = None
            return
        case = self.cases[self.index]
        reply = case.get("reply", lambda z: (self.pick(800, 12400), frame(
            [(w, 7) for w in body([check(z, 2)] + z, 2)], 2, self.pick)))(self.want)
        if reply:
            case["receipt_sent"] = reply
            self.put(now + reply[0], reply[1])
            self.at = None


def heard(case):
    """What the device must understand of a request."""
    return decode(merged(case["spans"]), 0) if case.get("idle", IDLE) >= IDLE else None


def merged(spans):
    out = []
    for m, ns in spans:
        if out and out[-1][0] == m:
            out[-1] = (m, out[-1][1] + ns)
        else:
            out.append((m, ns))
    return out


# ------------------------------------------------------------------ the judge
def judge(trace, cases):
    """Checks the whole trace from power-up. Returns the list of answers. Raises AssertionError."""
    recent, bus, last, turns = {}, 0, 0, []
    for t, changes in trace:
        for w, v in changes.items():
            assert t - recent.get(w, -IDLE) >= 250, ("edges too close", t, w)
            recent[w] = t
            bit = 1 << WIRES.index(w)
            new = bus & ~bit if v else bus | bit
            assert new != bus
            bus = new
        if last and len(turns) and before != 0:
            turns[-1][1].append((before, t - last))
        elif before_idle(last, t):
            turns.append([[t], []])
        else:
            turns[-1][1].append((0, t - last))
        before, last = bus, t
    assert bus == 0
    state, answers = State(), []
    # cut into requests: by the known number of spans of each
    flat = [s for start, spans in turns for s in [("idle", start[0])] + spans]
    i = 0
    for number, case in enumerate(cases):
        where = "request %d (%s): " % (number, case.get("name", ""))
        spans = merged(case["spans"])
        assert flat[i][0] == "idle", where + "something came before it"
        parts = [s for s in spans]
        pos = i + 1
        while parts:                            # a request may itself hold a long pause
            m, ns = parts.pop(0)
            got = flat[pos]
            assert got == (m, ns), (where, "sent", (m, ns), "seen", got)
            pos += 1
        i = pos
        rest = []
        while i < len(flat) and flat[i][0] != "idle":
            rest.append(flat[i])
            i += 1
        x = heard(case)
        if x is None:
            assert not rest, where + "an answer to a damaged request"
            answers.append(None)
            continue
        y, z = state.request(x)
        assert rest, where + "no answer"
        idle, delay = rest[0]
        low = 125 * (len(x) & 3)
        assert idle == 0 and 1050 + low <= delay <= 12600 + low, (where, "turn", delay)
        cut = next((n + 1 for n in range(1, len(rest)) if rest[n][0] == 10 and rest[n][1] >= 4200), None)
        assert cut, where + "the answer has no end"
        got = decode(rest[1:cut], 1, x)
        assert got == y, (where, "answer", got, "wanted", y)
        answers.append(y)
        rest = rest[cut:]
        if rest and 800 <= rest[0][1] <= 12400 and decode(rest[1:], 2) == z:
            state.receipt(z)
        case["delay"] = delay
    assert i == len(flat), "something came after the last request"
    return answers


def before_idle(last, t):
    return last == 0 or t - last >= IDLE - 2000


# ------------------------------------------------------------------ messages
def garbage(rng, pick):
    """A damaged record: any runs on masks 1 to 14, never the same mask twice in a row, 250 ns or more."""
    w, m = [], 15
    for _ in range(rng.randint(1, 7)):
        m = rng.choice([v for v in range(1, 15) if v != m])
        w.append((m, 1, rng.choice([rng.randint(300, 2000), 480, 480, 790, rng.randint(2900, 4000)])))
    return w


def good(x, rng, pick, repairs=0):
    records = [(w, 7) for w in body([check(x, 0)] + x, 0)]
    for _ in range(repairs):
        i = rng.randrange(len(records))
        w, k = records[i]
        bad = garbage(rng, pick) if rng.random() < .7 else runs_of(rng.randrange(256))
        final = i == len(records) - 1 or records[i + 1][1] != 7
        if k != 7:
            records[i:i + 1] = [(bad, k), (w, k)]
        elif rng.random() < .5 or final or i + 1 >= len(records):
            records[i:i + 1] = [(bad, 7), (w, 8)]
        else:
            records[i:i + 2] = [(bad, 7), records[i + 1], (w, 9)]
    return records


def payload(rng, n):
    return [rng.randrange(256) for _ in range(n)]


def picker(mode, rng):
    return {"min": lambda a, b: a, "max": lambda a, b: b, "vary": rng.randint}[mode]


LENGTHS = {0: 1, 1: 2, 3: 32, 5: 3, 6: 4, 9: 8, 12: 16, 28: 1, 35: 1, 39: 5}
REPAIR = (1, 8, 16, 24, 32, 39)


def forty(seed, mode):
    """Forty requests as BRIEF.md describes them, 12 of them damaged."""
    rng = random.Random(seed)
    pick = picker(mode, random.Random(seed + 1))
    fixed = set(LENGTHS) | set(REPAIR) | {8}
    slots = rng.sample([i for i in range(40) if i not in fixed], 12)
    kinds = dict(zip(slots, ["check", "leader", "short", "restart", "check", "leader", "short", "timing"] + ["timing"] * 4))
    cases = []
    for i in range(40):
        x = payload(rng, LENGTHS.get(i, rng.randint(1, 7)))
        kind = kinds.get(i, "repair" if i in REPAIR else "ok")
        cases.append(one(kind, x, rng, pick))
    return cases, pick


def one(kind, x, rng, pick):
    records = good(x, rng, pick, rng.randint(1, 3) if kind == "repair" else 0)
    how = {}
    if kind == "check":
        records = [(w, 7) for w in body([check(x, 0) ^ 1] + x, 0)]
    elif kind == "leader":
        how["lead"] = rng.choice([3500, 3400, 3819, 3900, 4000, 3000])
    elif kind == "restart":
        records[0] = (records[0][0], rng.choice([8, 9]))
    elif kind == "timing":
        w, k = records[0]
        records[0] = ([(w[0][0], 1, 480)] + w[1:], k)
    spans = frame(records, 0, pick, **how)
    if kind == "short":
        n = max(3, len(spans) // 2)
        spans = spans[:n]
    return dict(name=kind, spans=spans)


def damaged(rng, pick):
    """One damaged request of a random kind. The limits are kept by 100 ns."""
    x = payload(rng, rng.choice([1, 1, 2, 3, 5]))
    records = good(x, rng, pick, rng.randint(0, 2))
    i = rng.randrange(len(records))
    w, k = records[i]
    kind = rng.choice(["left", "width", "runs", "delimiter", "target", "gap", "pause", "close", "mask", "cut", "leader",
                       "early", "twice", "one", "many", "check", "symbol", "stuck"])
    how, idle, tail = {}, IDLE, []
    if kind == "left":
        records.append((garbage(rng, pick), 7))
    elif kind == "width":
        records = [(w, 7) for w in body([check(x, 0)] + x, 0)]
        i, j = rng.randrange(len(records)), rng.randrange(3)
        w = list(records[i][0])
        w[j] = (w[j][0], 1, rng.choice([480, 480, 200, 2400 if j == 1 else 2100]))
        records[i] = (w, 7)
    elif kind == "runs":
        records = [(w, 7) for w in body([check(x, 0)] + x, 0)]
        i = rng.randrange(len(records))
        w = list(records[i][0])
        n = rng.choice([-2, -1, 1, 2, 3, 4])
        if n < 0:
            w = w[:n] if rng.random() < .5 else w[-n:]
        else:
            extra = []
            for _ in range(n):
                extra.append((rng.choice([m for m in range(1, 15) if m != (extra or w)[-1][0] and m != w[0][0]]),
                              rng.randint(1, 4)))
            w = w + extra if rng.random() < .5 and extra else extra + w
        records[i] = (w, 7)
    elif kind == "delimiter":
        records[i] = (w, rng.choice([1, 3, 5, 6, 10, 11, (0, 1900), (0, 2309), (0, 2614), (0, 3100), (0, 12600)]))
    elif kind == "target":
        records = good(x, rng, pick)
        if rng.random() < .5:
            records[0] = (records[0][0], rng.choice([8, 9]))
        else:
            records[1] = (records[1][0], 9)
    elif kind == "gap":
        how["gap"] = rng.choice([400, 300, 480, 850, 1300, 5000])
    elif kind == "close":
        how["close"] = rng.choice([4100, 4390, 3650, 3000, 5000, 9700, 14900])
    elif kind == "leader":
        how["lead"] = rng.choice([3500, 3819, 3900, 4000, 3000, 2100, 600, 14300])
    elif kind == "early":
        idle = rng.choice([21900, 21900, 21500, 20100])
    elif kind == "one":
        records = records[:1] if rng.random() < .5 else [(runs_of(0), 7)]
        records = [(records[0][0], 7)]
    elif kind == "many":
        records = good(payload(rng, 33), rng, pick)
    elif kind == "check":
        records = [(w, 7) for w in body([check(x, 0) ^ rng.randint(1, 255)] + x, 0)]
    elif kind == "symbol":
        records = [(w, 7) for w in body([check(x, 0)] + x, 0)]
        i, j = rng.randrange(len(records)), rng.randrange(3)
        w = list(records[i][0])
        m = rng.choice([v for v in range(1, 15) if v not in [a for a, _ in w]])
        w[j] = (m, w[j][1])
        records[i] = (w, 7)
    spans = frame(records, 0, pick, **how)
    if kind == "pause":
        n = rng.randrange(2, len(spans) - 1)
        spans[n:n] = [(0, rng.choice([300, 620, 2130, 4250, 12600]))]
        if rng.random() < .3:
            spans = spans[:n] + spans[n + 1:]
            spans[n] = (0, spans[n][1])
    elif kind == "mask":
        n = rng.choice([0, len(spans) - 1])
        spans[n] = (rng.choice([m for m in (1, 2, 4, 5, 8, 9, 10) if m not in (spans[n][0],)]), spans[n][1])
        if n and spans[n - 1][0] == spans[n][0]:
            spans[n] = (9, spans[n][1])
    elif kind == "cut":
        n = rng.randrange(3, len(spans))
        while not spans[n - 1][0]:
            n -= 1
        spans = spans[:n]
    elif kind == "stuck":
        n = rng.randrange(2, len(spans) - 1)
        spans = spans[:n] + [(rng.choice([m for m in (1, 5, 15, 8) if m != spans[n - 1][0]]), rng.randint(24000, 60000))]
        if rng.random() < .5:
            spans += frame(good(x, rng, pick), 0, pick)[0 if spans[-1][0] != 1 else 1:]
    if kind == "twice":                     # a second, right frame too early after a damaged one
        records = [(w, 7) for w in body([check(x, 0) ^ 1] + x, 0)]
        spans = frame(records, 0, pick) + [(0, rng.choice([700, 900, 5000, 12000, 15000, 19000]))]
        lead = rng.choice([0, 0, 2])
        spans += frame(good(x, rng, pick), 0, pick, first=LEAD[lead])
    case = dict(name=kind, spans=merged(spans), idle=idle)
    return case if heard(case) is None and spaced(case["spans"]) else damaged(rng, pick)


def spaced(spans):
    """No wire changes twice within 250 ns, also when the message is damaged."""
    last, bus, t = [-IDLE] * 4, 0, 0
    for m, ns in spans + [(0, 0)]:
        for i in range(4):
            if (m ^ bus) >> i & 1:
                if t - last[i] < 250:
                    return False
                last[i] = t
        bus, t = m, t + ns
    return True


def receipts(rng, pick):
    """A way to answer the answer: right, or damaged."""
    kind = rng.choice(["right", "right", "none", "value", "check", "delay", "delay", "mark", "length", "leader", "close", "cut"])

    def reply(z):
        delay, data, how, k = pick(800, 12400), list(z), {}, 7
        if kind == "none":
            return None
        if kind == "value":
            data[0] ^= 1 << rng.randrange(8)
        if kind == "length":
            data = data * 2
        if kind == "delay":
            delay = rng.choice([700, 300, 12500, 13000, 18000])
        records = [(w, 7) for w in body([check(data, 2) ^ (kind == "check")] + data, 2)]
        if kind == "mark":
            records[1:] = [(garbage(rng, pick), 7), (records[1][0], 8)]
        spans = frame(records, 2, pick, first=1 if kind == "leader" else None, close=4100 if kind == "close" else None)
        return delay, spans[:-3] if kind == "cut" else spans
    return kind, reply


def rough(seed, mode, count=60):
    """Damaged and good requests in turn, with every kind of receipt."""
    rng = random.Random(seed)
    pick = picker(mode, random.Random(seed + 1))
    cases = []
    for _ in range(count // 2):
        cases.append(damaged(rng, pick))
        x = payload(rng, rng.choice([1, 2, 3, 4, 8]))
        kind, reply = receipts(rng, pick)
        cases.append(dict(name="after %s, receipt %s" % (cases[-1]["name"], kind), reply=reply,
                          spans=merged(frame(good(x, rng, pick, rng.randint(0, 4)), 0, pick)),
                          idle=rng.choice([IDLE, IDLE, IDLE + 41, 30000, 50000])))
    return cases, pick


def brief(u):
    return sum(k for _, k in runs_of(u))


def dense(state, rng, way):
    """32 bytes whose request (way 0) or answer (way 1) has the shortest records, or the longest (2, 3)."""
    better = max if way > 1 else min
    if way % 2 == 0:
        def grow(x):                        # the first record is what the check makes of it
            j, p = len(x) + 1, x[-1] if x else 0
            return {a: brief((a + 57 * ((p + j * 3) % 4)) & 255) for a in range(256)}
        x = []
        while len(x) < 32:
            cost = grow(x)
            low = better(cost.values())
            x.append(rng.choice([a for a in cost if cost[a] == low]))
        return x
    x, y, s = [], [], State()
    s.s = list(state.s)
    while len(x) < 32:
        j, p, cost = len(x) + 1, y[-1] if y else 0, {}
        for a in range(256):
            b = ((a * s.s[0] + s.s[1]) ^ s.s[2]) & 255
            cost[a] = brief((b + 57 * ((p + j * 3 + 1) % 4)) & 255)
        low = better(cost.values())
        x.append(rng.choice([a for a in cost if cost[a] == low]))
        y += s.request(x[-1:])[0]
    return x


def longest(seed, mode):
    """32 bytes at a time: the densest and the longest requests and answers, some with many repairs."""
    rng = random.Random(seed)
    pick = picker(mode, random.Random(seed + 1))
    state, cases = State(), []
    for i in range(12):
        x = dense(state, rng, (0, 1, 0, 1, 2, 3)[i % 6]) if i < 9 else payload(rng, 32)
        records = good(x, rng, pick)
        for n in range((0, 0, 1, 0, 2, 0, 0, 3, 0, 0, 4, 12)[i]):       # densest repairs: a run of one unit, three delimiters
            j = rng.randrange(1, len(records))
            if records[j][1] == 7 and records[j - 1][1] != 8:
                records[j:j + 1] = [([(1 + n % 14, 1)], 7), (records[j][0], 8)]
        cases.append(dict(name="dense", spans=frame(records, 0, pick)))
        state.receipt(state.request(x)[1])
    return cases, pick


def limits(outside):
    """One request for each limit of a request: exactly at it, or 100 ns outside. All with a good check."""
    rng = random.Random(outside)

    def pick(a, b):
        return rng.choice((a, b))

    def add(name, records, **how):
        cases.append(dict(name=name, spans=frame(records, 0, pick, **how)))

    def plain(n):
        x = payload(rng, n)
        return [(w, 7) for w in body([check(x, 0)] + x, 0)]
    cases = []
    for lead in (3600, 3611, 3660, 3719):
        unit = lead // 12

        def ends(k):
            return (k * unit - 100, k * unit + 155) if outside else (k * unit, k * unit + 55)
        for slot, most in ((0, 5), (1, 6), (2, 4)):
            for k in range(1, most + 1):
                for ns in ends(k):
                    if ns < 250:
                        continue
                    while True:
                        records = plain(3)
                        found = [w for w, _ in records if w[slot][1] == k]
                        if found:
                            break
                    found[0][slot] += (ns,)
                    add("run of %d units, %+d ns" % (k, ns - k * unit), records, lead=lead)
        for ns in ends(7):
            records = plain(3)
            records[1] = (records[1][0], (7, ns))
            add("delimiter 7, %+d ns" % (ns - 7 * unit), records, lead=lead)
        for ns in ends(8):
            records = plain(3)
            records[1:2] = [(garbage(rng, pick), 7), (records[1][0], (8, ns))]
            add("delimiter 8, %+d ns" % (ns - 8 * unit), records, lead=lead)
        for ns in ends(9):
            records = plain(3)
            records[1:3] = [(garbage(rng, pick), 7), records[2], (records[1][0], (9, ns))]
            add("delimiter 9, %+d ns" % (ns - 9 * unit), records, lead=lead)
        for ns in ends(2):
            add("gap, %+d ns" % (ns - 2 * unit), plain(2), lead=lead, gap=ns)
        for ns in (4100, 4390) if outside else (4200, 4290):
            add("closing hold %d ns" % ns, plain(2), lead=lead, close=ns)
    for ns in (3500, 3819) if outside else (3600, 3719):
        add("leader %d ns" % ns, plain(2), lead=ns)
    if outside:
        cases.append(dict(name="pause 21900 ns", spans=frame(plain(2), 0, pick), idle=21900))
    return cases, pick


def answered(trace, cases):
    """For each case: did anything follow before the next pause?"""
    times, bus = [], 0
    for t, changes in trace:
        for w, v in changes.items():
            bit = 1 << WIRES.index(w)
            bus = bus & ~bit if v else bus | bit
        times.append((t, bus))
    i, out = 0, []
    for case in cases:
        i += len(merged(case["spans"]))
        out.append(i + 1 < len(times) and times[i + 1][0] - times[i][0] < IDLE - 2000)
        i += 1
        while i < len(times) and not (times[i - 1][1] == 0 and times[i][0] - times[i - 1][0] >= IDLE - 2000):
            i += 1
    return out


def capture(repository, cases, pick, phase=0, limit=100_000_000):
    sys.path.insert(0, str(Path(repository) / "verif/invented"))
    from play import play
    return play(Requester(cases, pick), Path(__file__).with_name("candidate.py"), WIRES, phase, limit)[0]


def run(repository, cases, pick, phase=0):
    return judge(capture(repository, cases, pick, phase), cases)


EXAMPLE = """
22000/A 25600/- 26200/ABC 26680/CD 28180/ABCD 30280/A 30580/C 30880/CD 31780/ABCD 33880/AB 35080/D 35980/ABD
36280/ABCD 38980/AC 43180/- 44355/B 47955/- 48555/B 49155/AC 50055/BD 50655/ABCD 52755/CD 53655/B 55155/D
55455/ABCD 57555/BD 61755/- 62555/C 66155/- 66755/B 67655/AC 67955/CD 69155/ABCD 71255/AB 72155/BD 73355/CD
73955/ABCD 76055/AD 80255/-"""


def example():
    """The three frames of the sheet."""
    entries = [(int(t), sum(1 << WIRES.index(w) for w in m if w != "-"))
               for t, m in (e.split("/") for e in EXAMPLE.split())]
    spans = [(m, u - t) for (t, m), (u, _) in zip(entries, entries[1:])]
    request, answer, receipt = spans[:14], spans[15:26], spans[27:]
    assert decode(request, 0) == [0x99] and decode(answer, 1, [0x99]) == [0x30] and decode(receipt, 2) == [0x93]
    state = State()
    assert state.request([0x99]) == ([0x30], [0x93]) and state.s == [57, 4, 153]
    state.receipt([0x93])
    assert state.s == [170, 4, 153]
    return request, receipt


def main():
    repository, what = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "all"
    seeds = [int(a) for a in sys.argv[3:]] or [1]

    def report(name, answers, cases):
        delays = [c["delay"] for c in cases if "delay" in c]
        print("PASS %s: %d answers, %d silent, the answers began after %d to %d ns" % (
            name, len(answers) - answers.count(None), answers.count(None), min(delays), max(delays)), flush=True)
    if what in ("example", "all"):
        request, receipt = example()
        cases = [dict(name="sheet", spans=request, reply=lambda z: (800, receipt)), dict(name="again", spans=request)]
        report("example", run(repository, cases, min), cases)
    if what in ("forty", "all"):
        for seed in seeds:
            for i, (mode, phase) in enumerate(zip(("vary", "vary", "vary", "min", "max"), (0, 7, 14, 20, 3))):
                cases, pick = forty(100 * seed + i, mode)
                report("forty %d %s, phase %d" % (100 * seed + i, mode, phase), run(repository, cases, pick, phase), cases)
    for name, make in ("rough", rough), ("long", longest):
        if what in (name, "all"):
            for seed in seeds:
                for mode, phase in ("vary", 20), ("min", 7), ("max", 14):
                    cases, pick = make(seed, mode)
                    report("%s %d %s, phase %d" % (name, seed, mode, phase), run(repository, cases, pick, phase), cases)
    if what in ("limits", "all"):
        cases, pick = limits(False)
        report("limits", run(repository, cases, pick, 7), cases)
        for phase in (0, 7, 14, 20):
            cases, pick = limits(True)
            for case in cases:
                case["reply"] = lambda z: None
            wrong = [c["name"] for c, a in zip(cases, answered(capture(repository, cases, pick, phase), cases)) if a]
            print("phase %d, 100 ns outside: %d of %d were taken as legal: %s" % (
                phase, len(wrong), len(cases), "; ".join(wrong)), flush=True)


if __name__ == "__main__":
    main()
