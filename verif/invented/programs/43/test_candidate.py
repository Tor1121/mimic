"""My test of candidate.py: a requester and a judge, written from the sheet alone.

    PYTHONPATH=<repo>/sw python3 test_candidate.py [--repo REPO] [--phase NS] [--seed N] [--mode vary|min|max] [SUITE ...]
    MIMIC=<repo> python3 -m pytest test_candidate.py

REPO is the unpacked mimic repository (or set MIMIC). INVENTED_VERILOG=1 runs the Verilog too.
Suites: example, forty, lengths, damage, repairs, hurry, receipts,
patience, bytes. The judge looks only at the wires.
"""
import argparse
import os
import random
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CANDIDATE = HERE / "candidate.py"
WIRES = "ABCD"
QUIET = 22000
LEAD, SHUT = {0: 1, 1: 2, 2: 4}, {0: 5, 1: 10, 2: 9}
LEADER, CLOSING = (3600, 3719), (4200, 4290)
RECEIPT_DELAY = (800, 12400)
BAD = 480                       # a width that is no multiple of any U


# ------------------------------------------------------------------ the sheet

def check(x, d):
    c = 193 - 11 * d
    for j, a in enumerate(x):
        c = (c * 5 ^ (a + j * 17) ^ c // 8) & 255
    return c


def encode(b, j, p, d):
    """The runs of the coded byte b at index j after p."""
    r = (j + 2 * d + p // 16) % 4
    t = format(b ^ (85 * r), "08b")
    w = []
    while t:
        q = len(t) - len(t.lstrip(t[0]))
        w.append((5 if t[0] == "0" else 10, min(6, q)))
        if q > 6:
            w.append((9, q - 6))
        t = t[q:]
    return w


def turn(m, h, back=False):
    return 1 + (m - 1 - h) % 14 if back else 1 + (m - 1 + h) % 14


def words(coded, d, x=None):
    """All records of a frame without their delimiters."""
    out, p = [], 0
    for j, b in enumerate(coded):
        w = encode(b, j, p, d)
        if d == 1:
            w = [(turn(m, x[0] >> j % 8), k) for m, k in w]
        out.append(w)
        p = b
    return out


def spans(records, d, pick, lead=None, close=None, leader=None, gap=None):
    """records: a list of (runs, k of the delimiter). A run is (mask, k) or (mask, -ns)."""
    length = leader if leader is not None else pick(*LEADER)
    u = length // 12 if 300 <= length // 12 <= 330 else 305     # a false leader may be anything

    def run(m, k):
        return m, -k if k < 0 else pick(k * u, k * u + 55)
    out = [(LEAD[d] if lead is None else lead, length), run(0, 2) if gap is None else (0, gap)]
    for w, k in records:
        out += [run(*r) for r in w] + [run(15, k)]
    out.append((SHUT[d], pick(*CLOSING) if close is None else close))
    return out


def decode(frame, d, x=None):
    """The payload of a frame (mask, ns), or None. Exact, with all edits."""
    if len(frame) < 5 or frame[0][0] != LEAD[d] or not LEADER[0] <= frame[0][1] <= LEADER[1]:
        return None
    if frame[-1][0] != SHUT[d] or not CLOSING[0] <= frame[-1][1] <= CLOSING[1]:
        return None
    u = frame[0][1] // 12

    def fits(ns, k):
        return k * u <= ns <= k * u + 55
    if frame[1][0] or not fits(frame[1][1], 2):
        return None
    records, w = [], []
    for m, ns in frame[2:-1]:
        if m == 0:
            return None
        if m != 15:
            w.append((m, ns))
            continue
        if not w:
            return None
        if fits(ns, 7):
            records.append(w)
        elif d == 0 and fits(ns, 8) and records:
            records[-1] = w
        elif d == 0 and fits(ns, 9) and records:
            records[-1] = records[-1] + w
        else:
            return None
        w = []
    if w or not 2 <= len(records) <= 33:
        return None
    coded, p = [], 0
    for j, w in enumerate(records):
        if d == 1:
            w = [(turn(m, x[0] >> j % 8, True) if m < 15 else m, ns) for m, ns in w]
        found = []
        for b in range(256):
            runs = encode(b, j, p, d)
            if len(runs) == len(w) and all(m == n and fits(ns, k) for (m, k), (n, ns) in zip(runs, w)):
                found.append(b)
        if len(found) != 1:
            return None
        p = found[0]
        coded.append(p)
    if check(coded[:-1], d) != coded[-1] or (d == 2 and len(coded) != 2):
        return None
    return coded[:-1]


class State:
    def __init__(self):
        self.s = [9, 20, 111]

    def request(self, x):
        y, s = [], self.s
        for a in x:
            u = (a + s[0] - s[1] + s[2]) & 255
            y.append(u)
            s = [a, s[0], u]
        self.s = s
        return y, [((x[-1] + y[-1]) ^ y[0]) % 256]

    def receipt(self, z):
        k = z[0] % 3
        self.s = self.s[k:] + self.s[:k]
        self.s[0] ^= z[0]


# ------------------------------------------------------------------ the requester

class Case:
    """frame: spans of the request. x: what it means, None for silence. receipt: "ok" or a fault."""

    def __init__(self, name, frame, x, receipt="ok", after=QUIET, tail=()):
        self.name, self.frame, self.x, self.receipt, self.after = name, frame, x, receipt, after
        self.tail = list(tail)      # what else is sent on the turn after a delay: spans, the first idle
        self.heard = []             # (ns, mask) after the end of the request
        self.y = self.z = self.end = self.receipt_end = None


class Requester:
    def __init__(self, cases, pick):
        self.cases, self.pick, self.state = cases, pick, State()
        self.index, self.case = -1, None
        self.queue, self.bus, self.mine, self.last = [], 0, 0, 0
        self.next = cases[0].after
        self.mode = "wait"

    def send(self, t, frame):
        for m, ns in frame:
            self.queue.append((t, m))
            t += ns
        self.queue.append((t, 0))
        self.next = self.queue[0][0]

    def step(self, now, changes, wake):
        for w, v in changes.items():
            bit = 1 << WIRES.index(w)
            self.bus = self.bus & ~bit if v else self.bus | bit
        drive = {}
        if wake and self.next == now:
            if not self.queue:                          # the idle time is over: the next request
                self.index += 1
                self.case = case = self.cases[self.index]
                if case.x is not None:
                    case.y, case.z = self.state.request(case.x)
                self.mode = "send"
                self.send(now, case.frame)
            _, mask = self.queue.pop(0)
            drive = {w: 0 if mask >> i & 1 else None for i, w in enumerate(WIRES) if (mask ^ self.mine) >> i & 1}
            self.mine = mask
            self.next = self.queue[0][0] if self.queue else None
            if not self.queue:
                self.finished = now
                self.mode = {"send": "ending", "receipt": "receipt ending"}.get(self.mode, self.mode)
        if changes:
            case = self.case
            if self.mode == "ending":
                case.end, self.mode, self.frame = now, "listen", []
                if case.tail:
                    self.mode = "tail"
                    self.send(now + case.tail[0][1], case.tail[1:])
                    return {}, self.next
            elif self.mode == "receipt ending":
                case.receipt_end, self.mode = now, "over"
            elif self.mode in ("listen", "over"):
                case.heard.append((now, self.bus))
                self.listen(now)
            if not self.queue:
                more = self.index + 1 < len(self.cases)
                self.next = now + self.cases[self.index + 1].after if more and not self.bus else None
        return drive, self.next

    def listen(self, now):
        """After the answer comes the receipt, if the answer was right."""
        case, heard = self.case, self.case.heard
        if self.bus or self.mode != "listen" or case.y is None or len(heard) < 5:
            return
        frame = [(m, b - a) for (a, m), (b, _) in zip(heard, heard[1:])]
        if frame[-1][0] != SHUT[1] or not CLOSING[0] <= frame[-1][1] <= CLOSING[1]:
            return
        self.mode = "over"
        if decode(frame, 1, case.x) != case.y or case.receipt == "none":
            return
        z, delay, kind = list(case.z), self.pick(*RECEIPT_DELAY), case.receipt
        coded = z + [check(z, 2)]
        records, options = None, {}
        if kind == "check":
            coded[1] ^= 1
        elif kind == "value":
            z = [z[0] ^ 5]
            coded = z + [check(z, 2)]
        elif kind == "early":
            delay = 690
        elif kind == "late":
            delay = 12510
        elif kind == "first":
            delay = RECEIPT_DELAY[0]
        elif kind == "last":
            delay = RECEIPT_DELAY[1]
        elif kind == "lead":
            options = {"lead": 1}
        elif kind == "close":
            options = {"close": 4440}
        elif kind == "leader":
            options = {"leader": 3850}
        records = [(w, 7) for w in words(coded, 2)]
        if kind == "edit":                              # edits are for requests only
            records.insert(1, (records[0][0], 8))
        elif kind == "width":
            records[1] = ([(m, -BAD) if i == 0 else (m, k) for i, (m, k) in enumerate(records[1][0])], 7)
        elif kind == "short":
            records = records[:1]
        if kind in ("ok", "first", "last"):
            self.state.receipt(z)
        self.mode = "receipt"
        self.send(now + delay, spans(records, 2, self.pick, **options))


def judge(cases, trace):
    """A list of complaints. The state of the device is judged through its answers."""
    wrong, changed = [], {}
    for t, changes in trace:
        for w in changes:
            if t - changed.get(w, -250) < 250:
                wrong.append("wire %s changes twice within 250 ns at %d" % (w, t))
            changed[w] = t
    for i, c in enumerate(cases):
        name = "%d %s: " % (i, c.name)
        if c.end is None:
            wrong.append(name + "not sent")
        elif c.x is None:
            if c.heard:
                wrong.append(name + "an answer where silence was due")
        elif not c.heard:
            wrong.append(name + "no answer")
        else:
            delay, t = c.heard[0][0] - c.end, 160 * (c.x[0] >> 6)
            if not 1050 + t <= delay <= 12200 + t:
                wrong.append(name + "answer after %d ns" % delay)
            frame = [(m, b - a) for (a, m), (b, _) in zip(c.heard, c.heard[1:])]
            got = decode(frame, 1, c.x)
            if c.heard[-1][1] or got != c.y:
                wrong.append(name + "answer %s, not %s" % (got, c.y))
    return wrong


def edges(cases):
    """No request of mine breaks the rule of 250 ns a wire by itself."""
    for c in cases:
        t, before, last = 0, 0, {}
        for m, ns in c.frame + [(0, 0)]:
            for i in range(4):
                if (m ^ before) >> i & 1:
                    assert t - last.get(i, -250) >= 250, (c.name, t)
                    last[i] = t
            before, t = m, t + ns
        if c.x is not None or c.name.startswith("damage"):
            assert decode(c.frame, 0) == c.x, c.name


# ------------------------------------------------------------------ the suites

def chooser(mode, rng):
    return {"min": lambda a, b: a, "max": lambda a, b: b, "vary": rng.randint}[mode]


def plain(x):
    return [(w, 7) for w in words([*x, check(x, 0)], 0)]


def request(name, x, pick, **more):
    return Case(name, spans(plain(x), 0, pick), x, **more)


def damaged(w, rng):
    """The runs with one of them spoilt, or something else that is no code."""
    way, i = rng.randrange(6), rng.randrange(len(w))
    out = list(w)
    if way == 0:
        out[i] = (out[i][0], -BAD)
    elif way == 1:
        out[i] = (rng.choice([m for m in (1, 2, 3, 4, 6, 7, 8, 11, 12, 13, 14)]), out[i][1])
    elif way == 2:
        out = [(7, -BAD), (12, 5)]                      # as on the sheet
    elif way == 3:
        out = out[:rng.randrange(1, len(out))] if len(out) > 1 else [(out[0][0], 3)]
    elif way == 4:
        out = [(5, 6), (10, 6), (5, 6)]
    else:
        out = [(5, 2), (9, 1), (10, 5)]
    return legal(out)


def legal(w):
    """No two equal masks in a row, and no wire twice within 250 ns (all runs here last longer)."""
    return [r for i, r in enumerate(w) if i == 0 or r[0] != w[i - 1][0]]


def repaired(x, rng, much=False):
    """The same message with damage and its repairs."""
    out = []
    for w, _ in plain(x):
        way = rng.randrange(8) if much or rng.random() < 0.4 else 0
        part = rng.randrange(1, len(w)) if len(w) > 1 else 0
        if way == 1:
            out += [(damaged(w, rng), 7), (w, 8)]
        elif way == 2 and part:
            out += [(w[:part], 7), (w[part:], 9)]
        elif way == 3 and part:
            out += [(damaged(w, rng), 7), (w[:part], 8), (w[part:], 9)]
        elif way == 4:
            out += [(w, 7), (damaged(w, rng), 9), (damaged(w, rng), 8), (w, 8)]
        elif way == 5 and len(w) > 2:
            out += [(w[:1], 7)] + [([r], 9) for r in w[1:]]
        elif way == 6:
            other = encode(rng.randrange(256), 0, 0, 0)
            out += [(other, 7), (w, 8)]
        elif way == 7:
            out += [(damaged(w, rng), 7), (damaged(w, rng), 8), (w, 8)]
        else:
            out.append((w, 7))
    return out


def forty(seed, mode):
    """Forty requests as the brief describes them. My own order and choice."""
    rng = random.Random(seed)
    pick = chooser(mode, random.Random(seed + 1))
    cases = []
    kinds = ["ok"] * 22 + ["repair"] * 6 + ["check", "unknown", "short", "timing"] * 3
    kinds[-1] = "restart"
    rng.shuffle(kinds)
    lengths = {3: 32, 12: 16, 20: 32, 28: 1, 39: 5}
    for i, kind in enumerate(kinds):
        x = [rng.randrange(256) for _ in range(lengths.get(i, rng.randint(1, 7)))]
        r = plain(x)
        if kind == "ok":
            cases.append(request(kind, x, pick))
            continue
        if kind == "repair":
            cases.append(Case(kind, spans(repaired(x, rng, True), 0, pick), x))
            continue
        frame = spans(r, 0, pick)
        if kind == "check":
            coded = [*x, check(x, 0) ^ 1]
            frame = spans([(w, 7) for w in words(coded, 0)], 0, pick)
        elif kind == "unknown":
            frame = spans(r, 0, pick, leader=rng.choice([3850, 3900, 4050, 5000]))
        elif kind == "short":
            frame = frame[:rng.randrange(3, len(frame) - 1)]
        elif kind == "timing":
            frame[2] = (frame[2][0], BAD)
        elif kind == "restart":
            frame = spans([(r[0][0], 8)] + r[1:], 0, pick)
        cases.append(Case("damage " + kind, frame, None))
    return cases, pick


def lengths(seed, mode):
    rng = random.Random(seed)
    pick = chooser(mode, random.Random(seed + 1))
    cases = []
    for n in (32, 1, 31, 2, 32, 17, 8):
        cases.append(request("%d bytes" % n, [rng.randrange(256) for _ in range(n)], pick))
    for b in (0x55, 0xAA, 0, 255):              # few and many runs in all records
        cases.append(request("32 times %d" % b, [b] * 32, pick))
    x, p = [], 0                                # the shortest runs the code has, in every record
    for j in range(32):
        p = 0xAA ^ 85 * ((j + p // 16) % 4)
        x.append(p)
    cases.append(request("only single units", x, pick))
    return cases, pick


def damage(seed, mode):
    """Every kind of damage, each followed by a good message."""
    rng = random.Random(seed)
    pick = chooser(mode, random.Random(seed + 1))
    cases = []

    def bad(name, frame):
        cases.append(Case("damage " + name, frame, None))
        cases.append(request("after " + name, [rng.randrange(256) for _ in range(rng.choice((1, 2, 3)))], pick))

    def some():
        x = [rng.randrange(256) for _ in range(rng.choice((2, 3, 4)))]
        return x, plain(x)
    for leader in (3490, 3850, 4000, 4245, 1000, BAD, 9000):
        bad("leader %d" % leader, spans(some()[1], 0, pick, leader=leader))
    for lead in (2, 4, 3, 5, 9, 15, 14, 8):
        bad("leader mask %d" % lead, spans(some()[1], 0, pick, lead=lead))
    for gap in (300, 480, 780, 1000, 2100, 15000):
        bad("gap %d" % gap, spans(some()[1], 0, pick, gap=gap))
    for close in (1500, 3700, 4095, 4440, 4800, 9000):
        bad("close %d" % close, spans(some()[1], 0, pick, close=close))
    for close in (9, 10, 6, 1, 15):
        f = spans(some()[1], 0, pick)
        f[-1] = (close, f[-1][1])
        if close == 15:
            del f[-2]
        bad("close mask %d" % close, f)
    for i, k in ((0, 8), (0, 9), (1, 5), (1, 6), (1, 10), (1, 12), (2, 1), (2, 20), (0, 3), (1, -1995), (1, -1700)):
        r = some()[1]
        r[i] = (r[i][0], k)
        bad("delimiter %d of %d" % (k, i), spans(r, 0, pick))
    for ns in (150, 200, BAD, 490, 780, 1090, 1385, 1690, 15000):
        for i in (0, 1):
            r = some()[1]
            w = r[i][0]
            j = rng.randrange(len(w))
            w[j] = (w[j][0] if ns > 250 else 14 if w[j][0] == 10 else 13, -ns)
            f = spans(r, 0, pick)
            if ns < 250:                        # a short glitch on one wire only: keep 250 ns a wire
                f = spans(some()[1], 0, pick)
                at = next(q for q in range(2, len(f)) if f[q][0] == 15)
                f[at:at + 1] = [(15, 900), (7, 250), (15, 950)]
            bad("run of %d in %d" % (ns, i), f)
    for m in (1, 2, 3, 4, 6, 7, 8, 11, 12, 13, 14, 9):
        r = some()[1]
        w = r[1][0]
        w[-1] = (m, w[-1][1])
        bad("mask %d" % m, spans([(legal(w), k) for w, k in r], 0, pick))
    for w in ([(5, 7), (10, 1)], [(5, 8)], [(10, 8)], [(5, 6), (9, 1), (5, 1)], [(10, 6), (9, 1), (10, 1)],
              [(5, 5), (9, 1), (10, 2)], [(9, 8)], [(5, 6), (10, 1)], [(5, 6), (10, 3)], [(5, 6), (9, 3)],
              [(10, 14)], [(5, 14)], [(9, 14)], [(9, 16)], [(9, 20)], [(5, 16)], [(5, 1), (10, 1)] * 9,
              [(7, 14)], [(7, 30)], [(5, 14), (10, 2)]):
        r = some()[1]
        bad("word %s" % w, spans([r[0], (w, 7)] + r[2:], 0, pick))
        bad("dead word %s" % w, spans([(r[0][0], 3), (w, 7)] + r[1:], 0, pick))
    for hurt in ([(9, 16)], [(9, 20)], [(7, 20)], [(7, 1)]):
        for k in (7, 8, 9, 10):
            r = some()[1]
            bad("dead %s %d" % (hurt, k), spans([(r[0][0], 3), (hurt, k)], 0, pick))
            bad("dead %s %d twice" % (hurt, k), spans([(r[0][0], 11), (hurt, k), (hurt, k)], 0, pick))
    for name, change in (("append", 7), ("replace a hole", 8), ("extend by a whole byte", 9)):
        x, r = some()
        bad(name, spans([r[0], (r[0][0], change)] + r[1:] if change != 8 else r[:-1] + [(r[-1][0], 8)], 0, pick))
    for a, b in (([(5, 3)], [(5, 5)]), ([(5, 6)], [(5, 2)]), ([(5, 6), (9, 1)], [(9, 1)]), ([(5, 4)], [(9, 4)]),
                 ([(5, 6)], [(9, 1), (5, 1)]), ([(7, 3)], [(10, 5)]), ([(5, 3)], [(7, 5)]), ([(10, 6)], [(9, 3)])):
        x, r = some()
        bad("join %s %s" % (a, b), spans([r[0], (a, 7), (b, 9)] + r[2:], 0, pick))
    x, r = some()
    bad("damage left in", spans([r[0], ([(7, 3), (10, 5)], 7)] + r[2:], 0, pick))
    x, r = some()
    bad("no record", spans([], 0, pick))
    bad("one record", spans(r[:1], 0, pick))
    x = [rng.randrange(256) for _ in range(33)]
    bad("33 bytes", spans(plain(x), 0, pick))
    x, r = some()
    f = spans(r, 0, pick)
    f[5:5] = [(0, 600)]
    bad("idle inside", f)
    f = spans(r, 0, pick)
    at = next(q for q in range(2, len(f)) if f[q][0] == 15)
    f[at + 1:at + 1] = [(0, 640)]
    bad("idle after a delimiter", f)
    f = spans(r, 0, pick)
    f[2:2] = [(15, 2170)]
    bad("a delimiter first", f)
    f = spans(r, 0, pick)
    for n in range(1, len(f)):                  # broken off after every run
        bad("broken off after %d runs" % n, f[:n] if f[n - 1][0] else f[:n + 1])
    f = spans(r, 0, pick)
    bad("not closed", f[:-1])
    f = spans([r[0], (r[1][0] + [(5 if r[1][0][-1][0] == 10 else 10, 1)], 7)], 0, pick)
    del f[-2]
    bad("close after an unfinished record", f)
    return cases, pick


def repairs(seed, mode):
    rng = random.Random(seed)
    pick = chooser(mode, random.Random(seed + 1))
    cases = []
    for b in (0, 255, 1, 128, 127, 254):        # the bytes with the long-run mask, split between its runs
        x = [b, 7]
        r = plain(x)
        for part in range(1, len(r[0][0])):
            w = r[0][0]
            cases.append(Case("split %d" % b, spans([(w[:part], 7), (w[part:], 9)] + r[1:], 0, pick), x))
    w = [(m, k) for m, k in plain([3, 9])[0][0]]
    x = [3, 9]
    for hurt in ([(9, 16)], [(9, 20)], [(5, 20)], [(7, 40)], [(5, 14)], [(5, 14), (10, 1)], [(5, 1), (10, 1)] * 12,
                 [(6, 1), (5, 8)], [(5, -270), (13, 4)], [(9, 14)], [(5, 13), (9, 13), (10, 13)]):
        r = plain(x)
        cases.append(Case("hurt %s" % hurt, spans([(hurt, 7), (w, 8)] + r[1:], 0, pick), x))
        cases.append(Case("hurt again %s" % hurt, spans([(w, 7), (hurt, 9), (w, 8)] + r[1:], 0, pick), x))
    for i in range(24):
        x = [rng.randrange(256) for _ in range(32 if i in (5, 11) else rng.randint(1, 6))]
        cases.append(Case("repair", spans(repaired(x, rng, True), 0, pick), x))
    return cases, pick


def hurry(seed, mode):
    """Pieces as short as they can be, as many as they like: the processor must still be in time."""
    rng = random.Random(seed)
    pick = chooser(mode, random.Random(seed + 1))
    cases = []
    for n in (1, 2, 5, 32):
        for many in range(8):
            x, out = [rng.randrange(256) for _ in range(n)], []
            for i, (w, _) in enumerate(plain(x)):
                last = i >= n - 1
                if many == 0 or many == 7 and rng.random() < 0.5:
                    out += [(w[:1], 7)] + [([r], 9) for r in w[1:]]
                elif many < 6 or many == 6 and last:
                    out += [([(rng.choice((5, 7, 10)), 1)], 7)] + [([(5, 1)], 8)] * (many + 20 * last) + [(w, 8)]
                else:
                    out.append((w, 7))
            cases.append(Case("hurry %d/%d" % (n, many), spans(out, 0, pick), x))
    return cases, pick


def receipts(seed, mode):
    """The state is right only if exactly the good receipts count."""
    rng = random.Random(seed)
    pick = chooser(mode, random.Random(seed + 1))
    cases = []
    for kind in ("ok", "none", "check", "value", "early", "late", "first", "last", "lead", "close", "leader",
                 "edit", "width", "short"):
        for _ in range(2):
            x = [rng.randrange(256) for _ in range(rng.randint(1, 3))]
            cases.append(request("receipt " + kind, x, pick, receipt=kind))
        cases.append(request("after " + kind, [rng.randrange(256)], pick))
    x = [1, 2, 3]
    first = request("power-up, too early", x, pick, after=21900)
    first.x, first.name = None, "early: power-up"
    cases.insert(0, first)
    early = Case("early: 21900 after the last edge", spans(plain(x), 0, pick), None, after=21900)
    cases.insert(3, early)
    # a second request on the same turn, after a damaged one and after silence
    f = spans(plain([5]), 0, pick)
    cases.append(Case("early: twice", spans(plain([6]), 0, pick, leader=3900), None, tail=[(0, 15000)] + f))
    cases.append(request("after twice", [9], pick))
    return cases, pick


def patience(seed, mode):
    """Wires that hang, and long pauses."""
    rng = random.Random(seed)
    pick = chooser(mode, random.Random(seed + 1))
    cases = [request("late first request", [77], pick, after=2_500_000)]
    for m in (1, 2, 4, 5, 9, 10, 15, 6):
        f = spans(plain([m, 3]), 0, pick)
        cases.append(Case("damage %d hangs as a leader" % m, [(m, 60000)], None))
        cases.append(request("after it", [rng.randrange(256)], pick))
        cases.append(Case("damage %d hangs in a frame" % m, f[:4] + [(m, 90000)] if f[3][0] != m else
                          f[:3] + [(m, 90000)], None))
        cases.append(request("after it", [rng.randrange(256)], pick, after=rng.choice((22000, 22015, 40000))))
    for after in (22000, 22100, 25000, 60000, 1_900_000, 2_100_000, 5_000_000):
        cases.append(request("%d of idle" % after, [rng.randrange(256), 1], pick, after=after))
    return cases, pick


def all_bytes(seed, mode):
    """Every byte in several places of a frame."""
    rng = random.Random(seed)
    pick = chooser(mode, random.Random(seed + 1))
    order = [*range(256)]
    rng.shuffle(order)
    return [request("bytes", order[i:i + 32], pick) for i in range(0, 256, 32)], pick


SUITES = {"forty": forty, "lengths": lengths, "damage": damage, "repairs": repairs, "hurry": hurry, "receipts": receipts,
          "patience": patience, "bytes": all_bytes}


def run(suite, seed=1, mode="vary", phase=0, candidate=CANDIDATE):
    from play import play
    cases, pick = SUITES[suite](seed, mode)
    edges(cases)
    trace, _ = play(Requester(cases, pick), candidate, WIRES, phase=phase, limit=100_000_000)
    return cases, trace, judge(cases, trace)


SHEET = """22000/A 25600/- 26200/ABC 26680/CD 28180/ABCD 30280/AC 30880/BD 32080/AC
32680/ABCD 35080/BD 35980/AC 37180/BD 37480/ABCD 39580/AC 43780/-
44830/B 48430/- 49030/AD 50230/BCD 50530/AD 50830/BCD 51130/AD 51430/ABCD
53530/ABC 53830/CD 54430/ABC 54730/CD 55330/ABC 55630/CD 55930/ABCD 58030/BD 62230/-
63030/C 66630/- 67230/AC 67530/BD 69030/AC 69630/ABCD 71730/AC 72330/BD 73830/AC
74130/ABCD 76230/AD 80430/-"""


def printed():
    """The three frames of the worked exchange as spans."""
    points = [(int(t), sum(1 << WIRES.index(w) for w in pins if w != "-"))
              for t, pins in re.findall(r"(\d+)/([A-D]+|-)", SHEET)]
    s = [(m, b - a) for (a, m), (b, _) in zip(points, points[1:])]
    ends = [i for i, (m, ns) in enumerate(s) if m == 0 and ns in (800, 1050)]
    return s[:ends[0]], s[ends[0] + 1:ends[1]], s[ends[1] + 1:]


def test_the_sheet():
    """My reading of the sheet explains its example."""
    one, two, three = printed()
    assert decode(one, 0) == [0x3C] and decode(two, 1, [0x3C]) == [0xA0] and decode(three, 2) == [0x7C]
    s = State()
    assert s.request([0x3C]) == ([0xA0], [0x7C]) and s.s == [60, 9, 160]
    s.receipt([0x7C])
    assert s.s == [117, 160, 60]
    for d in (0, 1, 2):
        for n in range(1, 33):
            x = [(j * 87 + n * 3) % 256 for j in range(n if d < 2 else 1)]
            for pick in (min, max):
                f = spans([(w, 7) for w in words([*x, check(x, d)], d, x)], d, lambda a, b: pick(a, b))
                assert decode(f, d, x) == x


def test_the_example():
    from play import play
    case = Case("the sheet", printed()[0], [0x3C])
    again = request("again", [1, 2], min)
    trace, _ = play(Requester([case, again], min), CANDIDATE, WIRES)
    assert not judge([case, again], trace) and case.y == [0xA0]


def _suite(name, **more):
    assert not run(name, **more)[2]


def test_forty_varied(): _suite("forty", seed=11)
def test_forty_shortest(): _suite("forty", seed=12, mode="min", phase=7)
def test_forty_longest(): _suite("forty", seed=13, mode="max", phase=14)
def test_lengths_shortest(): _suite("lengths", mode="min", phase=20)
def test_lengths_longest(): _suite("lengths", mode="max")
def test_damage(): _suite("damage", phase=7)
def test_repairs_shortest(): _suite("repairs", mode="min")
def test_repairs_varied(): _suite("repairs", phase=14)
def test_short_pieces(): _suite("hurry", mode="min")
def test_receipts(): _suite("receipts")
def test_patience(): _suite("patience", phase=20)
def test_every_byte(): _suite("bytes", mode="min")


repo = Path(os.environ.get("MIMIC", HERE / "mimic"))
if "--repo" in sys.argv:
    repo = Path(sys.argv[sys.argv.index("--repo") + 1])
sys.path.insert(0, str(repo / "verif" / "invented"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo")
    parser.add_argument("--phase", type=int, default=0)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--mode", default="vary", choices=("vary", "min", "max"))
    parser.add_argument("suite", nargs="*", default=["example"])
    a = parser.parse_args()
    bad = 0
    for suite in a.suite:
        if suite == "example":
            test_the_sheet()
            test_the_example()
            print("PASS example")
            continue
        cases, trace, wrong = run(suite, a.seed, a.mode, a.phase)
        delays = [c.heard[0][0] - c.end for c in cases if c.heard]
        print("FAIL" if wrong else "PASS", suite, a.seed, a.mode, "phase", a.phase, len(cases), "requests,",
              len(trace), "events, answers after %d to %d ns" % (min(delays), max(delays)) if delays else "no answers")
        print("".join("    %s\n" % w for w in wrong[:40]), end="", flush=True)
        bad |= bool(wrong)
    return bad


if __name__ == "__main__":
    sys.exit(main())
