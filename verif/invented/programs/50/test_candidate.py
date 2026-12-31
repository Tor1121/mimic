"""My own test of Orchid Sound: a requester and a judge written from the sheet.

    MIMIC=/path/to/mimic python3 -m pytest -q test_candidate.py       (or put it in the repository's directory)
    MIMIC=/path/to/mimic python3 test_candidate.py forty 7 vary 14    (one run: scenario, seed, mode, phase)

Nothing here is taken from candidate.py: the byte code, the list edits and the state are written
a second time from the sheet. The judge reads only the trace of the wires and the list of what was
meant to be sent. INVENTED_VERILOG=1 also runs the chip's Verilog.
"""
import os
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in (Path(os.environ.get("MIMIC", HERE)), HERE, *HERE.parents, HERE / "mimic")
            if (p / "verif" / "invented" / "play.py").exists())
sys.path.insert(0, str(ROOT / "verif" / "invented"))
from play import play  # noqa: E402

WIRES = "ABCD"
QUIET = 22000
LEADER, CLOSE = (1, 2, 4), (5, 10, 9)


# ------------------------------------------------------------------ the sheet
def check_byte(x, d):
    c = 155 + 7 * d
    for a in x:
        c = (((c << 1) | (c >> 7)) + (a ^ c) + 3 * a) & 255
    return c


def w_of(b, j, p, d):
    """The four runs (mask, k) of coded byte b."""
    r = (j + d + p // 8) & 3
    t = [(b >> (2 * i)) & 3 for i in range(4)]
    w = []
    for i in range(4):
        u = sum(v * (-1) ** bin(i & jj).count("1") for jj, v in enumerate(t))
        u += 6 * (i != 0)
        w.append((1 + 4 * (i % 2) + u % 4, 1 + ((u // 4 + r) % 4)))
    return w


def coded(x, d):
    return x[::-1] + [check_byte(x, d)]


def w_list(data, d):
    p, out = 0, []
    for j, b in enumerate(data):
        out.append(w_of(b, j, p, d))
        p = b
    return out


def turned(w, j, x, back=False):
    h = x[j % len(x)] ^ x[-1 - j % len(x)] ^ len(x)
    return [(1 + (m - 1 + (-h if back else h)) % 14, k) for m, k in w]


def unpack(ws, d):
    p, data = 0, []
    if not 2 <= len(ws) <= 33:
        return None
    for j, w in enumerate(ws):
        fits = [b for b in range(256) if w_of(b, j, p, d) == list(w)]
        if len(fits) != 1:
            return None
        p = fits[0]
        data.append(p)
    x = data[:-1][::-1]
    return x if coded(x, d) == data else None


def operate(s, x):
    s, y = list(s), []
    for a in x:
        i = a % 3
        y.append(a ^ s[i])
        v = (s[i] + a + 1) & 255
        s = [(b + v) & 255 if j != i else v for j, b in enumerate(s)]
    return s, y


def receipt_of(x, y):
    return [(x[0] + 5 * y[0] + y[-1]) % 256]


def after_receipt(s, z):
    k = z[0] % len(s)
    s = s[k:] + s[:k]
    s[0] ^= z[0]
    return s


# ------------------------------------------------------------------ a frame as spans (mask, ns)
class Pick:
    def __init__(self, seed, mode):
        self.r, self.mode = random.Random(seed), mode

    def __call__(self, lo, hi):
        return lo if self.mode == "min" else hi if self.mode == "max" else self.r.randint(lo, hi)


def frame(records, d, pick, leader=None, seal=None, gap=None):
    """records: a list of (runs, k of the delimiter). A run is (mask, k) or (mask, -ns)."""
    lead = leader or (LEADER[d], pick(3600, 3719))
    u = lead[1] // 12 if 3600 <= lead[1] <= 3719 else 304
    out = [lead, (0, gap or 2 * u + pick(0, 55))]
    for runs, k in records:
        out += [(m, -n if n < 0 else n * u + pick(0, 55)) for m, n in [*runs, (15, k)]]
    return out + ([] if seal == "none" else [seal or (CLOSE[d], pick(4200, 4290))])


def good(x, d, pick):
    return frame([(w, 7) for w in w_list(coded(x, d), d)], d, pick)


def neat(spans):
    """No two changes of one wire are closer than 250 ns, and no run repeats the mask before it."""
    t, last, old = 0, {}, 0
    for m, ns in [*spans, (0, 0)]:
        if m == old:
            return False
        for i in range(4):
            if (m ^ old) >> i & 1:
                if t - last.get(i, -250) < 250:
                    return False
                last[i] = t
        t, old = t + ns, m
    return True


# ------------------------------------------------------------------ what the requester sends
def repaired(ws, r):
    """Legal repairs that leave exactly ws."""
    def junk():
        while True:
            w = []
            for _ in range(r.randint(1, 6)):
                m = r.choice([m for m in range(1, 15) if not w or m != w[-1][0]])
                w.append((m, r.choice([1, 2, 3, 4, 5, -480, -480, -1430, r.randint(1, 6)])))
            return w
    records, i = [], 0
    while i < len(ws):
        what = r.random()
        if what < 0.3:                                  # a wrong one, then the right one in its place
            records += [(junk(), 7)] + [(junk(), 9)] * r.randint(0, 2) + [(ws[i], 9)]
        elif what < 0.55 and i + 1 < len(ws):           # the later one first
            records += [(ws[i + 1], 7), (ws[i], 8)]
            i += 1
        elif what < 0.7 and i + 2 < len(ws):            # two before the last
            records += [(ws[i + 2], 7), (ws[i], 8), (ws[i + 1], 8)]
            i += 2
        elif what < 0.8 and i + 1 < len(ws):            # the last one is replaced after an insertion
            records += [(junk(), 7), (ws[i], 8), (ws[i + 1], 9)]
            i += 1
        else:
            records.append((ws[i], 7))
        i += 1
    return records


def damaged(kind, x, r, pick):
    ws = w_list(coded(x, 0), 0)
    rec = [(w, 7) for w in ws]
    i = r.randrange(len(rec))
    n = r.randrange(4)
    w = list(ws[i])
    if kind == "check":
        return frame([(v, 7) for v in w_list(x[::-1] + [check_byte(x, 0) ^ r.choice([1, 2, 16, 128, 255])], 0)], 0, pick)
    if kind == "unknown":
        lead = r.choice([(1, 3500), (1, 3819), (1, 4300), (1, 1800), (1, 7000), (2, 3650), (4, 3650), (3, 3650), (1, 2405)])
        return frame(rec, 0, pick, leader=lead)
    if kind == "short":
        spans = good(x, 0, pick)
        j = r.randrange(1, len(spans))
        while not spans[j - 1][0]:
            j += 1
        return spans[:j]
    if kind == "timing":
        spans = good(x, 0, pick)
        body = [j for j in range(2, len(spans) - 1) if spans[j][0] != 15]
        j = r.choice(body)
        return spans[:j] + [(spans[j][0], r.choice([480, 480, 800, 1070, 1400, 1950, 3000]))] + spans[j + 1:]
    if kind == "delimiter":
        rec[i] = (ws[i], r.choice([1, 2, 3, 4, 5, 6, 10, 11, 12, 14, -480, -1950, -2310, -2620, -3000]))
        return frame(rec, 0, pick)
    if kind == "restart":
        return frame([(ws[0], r.choice([8, 9]))] + rec[r.randint(0, 1):], 0, pick)
    if kind == "mask":
        while True:
            m = r.randint(1, 14)
            if m not in (w[n][0], *[w[j][0] for j in (n - 1, n + 1) if 0 <= j < 4]):
                w[n] = (m, w[n][1])
                break
        rec[i] = (w, 7)
        return frame(rec, 0, pick)
    if kind == "width":
        w[n] = (w[n][0], w[n][1] % 4 + 1)
        rec[i] = (w, 7)
        return frame(rec, 0, pick)
    if kind == "runs":
        del w[r.choice([0, 3])]
        rec[i] = (w if r.random() < 0.5 else [*ws[i], (r.randint(1, 4), r.randint(1, 4))], 7)
        return frame(rec, 0, pick)
    if kind == "five":                                  # a fifth run in front of a right record
        first = r.choice([m for m in range(1, 9) if m != ws[i][0][0]])
        rec[i] = ([(first, r.choice([1, 2, 3, 4, -480]))] + ws[i], 7)
        return frame(rec, 0, pick)
    if kind == "gap":
        return frame(rec, 0, pick, gap=r.choice([300, 480, 500, 780, 910, 1250, 2200, 4240]))
    if kind == "seal":
        return frame(rec, 0, pick, seal=r.choice([(5, 4100), (5, 4390), (5, 3650), (5, 6000), (5, 620), (10, 4240),
                                                  (9, 4240), (4, 4240), (1, 4240)]))
    if kind == "open":                                  # the close comes before the delimiter
        return frame(rec, 0, pick)[:-2] + [(5 if ws[-1][3][0] != 5 else 9, 4240)]
    if kind == "hole":
        spans = good(x, 0, pick)
        j = r.randrange(3, len(spans) - 1)
        return spans[:j] + [(0, r.choice([300, 620, 2140, 4240]))] + spans[j:]
    if kind == "empty":                                 # a delimiter right after the pause
        return frame([([], 7)] + rec, 0, pick)
    if kind == "none":
        return frame([], 0, pick)
    if kind == "one":
        return frame(rec[:1], 0, pick)
    if kind == "many":
        return frame([(v, 7) for v in w_list(coded([r.randrange(256) for _ in range(33)], 0), 0)], 0, pick)
    if kind == "answer":                                # right in every way, but of the other direction
        return frame([(v, 7) for v in w_list(coded(x, 1), 1)], 0, pick)
    if kind in ("skew", "blink"):                       # the wires do not change together, or all let go for a moment
        x = [r.randrange(256) for _ in range(3)]
        spans = good(x, 0, pick)
        j = r.randrange(3, len(spans) - 1)
        old, new = spans[j - 1][0], spans[j][0]
        between = [m for m in (old & new, old | new) if m not in (0, old, new)] if kind == "skew" else [0]
        return spans[:j] + [(r.choice(between or [0]), r.randint(100, 200))] + spans[j:]
    if kind == "stuck":                                 # a wire stays low, in a message or alone
        m = r.choice([1, 2, 4, 5, 8, 15])
        return r.choice([[], good(x, 0, pick)[:r.choice([4, 6])]]) + [(m, r.choice([8000, 9000, 23000, 26000, 45000]))]
    if kind == "decoy":                                 # the closing mask, held rightly, but not released
        return frame(rec, 0, pick)[:-1] + [(5, 4240), (15, 2140), (5, 4240)]
    if kind == "twice":                                 # a whole request, 21.9 us of idle, a whole request
        return good(x, 0, pick)[:-1] + [(5, 4400), (0, 21900)] + good(x, 0, pick)
    raise ValueError(kind)


KINDS = ("check unknown short timing delimiter restart mask width runs five gap seal open hole empty none one many "
         "answer decoy twice skew blink stuck").split()
RECEIPTS = "wrong missing late early leader alone broken timing".split()
AT_THE_LIMIT = "first latest".split()


class Case:
    def __init__(self, kind, x, spans, valid, reply="right"):
        self.kind, self.x, self.spans, self.valid, self.reply = kind, x, spans, valid, reply


def make(kind, x, r, pick):
    if kind == "repair":
        while True:
            spans = frame(repaired(w_list(coded(x, 0), 0), r), 0, pick)
            if neat(spans):
                return Case(kind, x, spans, True)
    if kind in KINDS:
        for _ in range(1000):
            spans = damaged(kind, x, r, pick)
            if neat(spans):
                return Case(kind, x, spans, False)
        raise RuntimeError("no neat " + kind)
    return Case(kind, x, good(x, 0, pick), True, kind if kind in RECEIPTS + AT_THE_LIMIT else "right")


def forty(seed, mode):
    """As the practice test does it: 40 requests, 12 of them damaged, 6 repaired."""
    r, pick = random.Random(seed), Pick(seed ^ 12389, mode)
    kinds = ["ok"] * 40
    anchors = {0, 1, 3, 5, 6, 8, 9, 12, 16, 24, 28, 32, 35, 39}
    slots = r.sample(sorted(set(range(40)) - anchors), 12)
    for i in (1, 8, 16, 24, 32, 39):
        kinds[i] = "repair"
    for i, kind in zip(slots, ["check", "unknown", "short", "restart"] + ["check", "unknown", "short", "timing"] * 2):
        kinds[i] = kind
    out = []
    for i, kind in enumerate(kinds):
        n = {0: 1, 1: 2, 3: 32, 5: 3, 6: 4, 9: 8, 12: 16, 28: 1, 35: 1, 39: 5}.get(i, r.randint(1, 7))
        out.append(make(kind, [0x15] if not i else [r.randrange(256) for _ in range(n)], r, pick))
    return out


def damage(seed, mode):
    """Every kind of damage, each followed by a good message."""
    r, pick = random.Random(seed), Pick(seed, mode)
    out = []
    for kind in r.sample(KINDS, len(KINDS)):
        out.append(make(kind, [r.randrange(256) for _ in range(r.randint(1, 3))], r, pick))
        out.append(make(r.choice(["ok", "repair"]), [r.randrange(256) for _ in range(r.randint(1, 3))], r, pick))
    return out


def receipts(seed, mode):
    """Receipts that are wrong or missing. The state shows whether they counted."""
    r, pick = random.Random(seed), Pick(seed, mode)
    out = []
    for kind in r.sample(RECEIPTS + AT_THE_LIMIT, len(RECEIPTS + AT_THE_LIMIT)):
        for k in (kind, "ok"):
            out.append(make(k, [r.randrange(256) for _ in range(r.randint(1, 4))], r, pick))
    return out


def longest(seed, mode):
    """32 bytes each time, some with the shortest runs there are, and repairs."""
    r, pick = random.Random(seed), Pick(seed, mode)

    def fast():
        """Choose each coded byte for the shortest record."""
        data = []
        for j in range(32):
            p = data[-1] if data else 0
            data.append(min(r.sample(range(256), 256), key=lambda b: sum(k for _, k in w_of(b, j, p, 0))))
        return data[::-1]
    return [make(kind, fast() if i % 2 else [r.randrange(256) for _ in range(32)], r, pick)
            for i, kind in enumerate(["ok", "ok", "repair", "repair", "ok", "ok", "check", "ok"])]


def quick(seed, mode):
    """Requests whose receipts have the shortest records there are."""
    r, pick, s, out = random.Random(seed), Pick(seed, mode), [1, 0, 2], []

    def length(x):
        z = receipt_of(x, operate(s, x)[1])
        return [sum(k for _, k in w) for w in w_list(coded(z, 2), 2)]
    for _ in range(8):
        x = min(([r.randrange(256) for _ in range(r.randint(1, 3))] for _ in range(1500)), key=length)
        s, y = operate(s, x)
        s = after_receipt(s, receipt_of(x, y))
        out.append(make("ok", x, r, pick))
    return out


SCENARIOS = dict(forty=forty, damage=damage, receipts=receipts, longest=longest, quick=quick)


# ------------------------------------------------------------------ the requester
class Requester:
    def __init__(self, cases, seed, mode):
        self.cases, self.pick = cases, Pick(seed + 1, mode)
        self.index, self.queue, self.low, self.bus = 0, [], 0, 0
        self.next, self.s = QUIET, [1, 0, 2]
        self.wait = None                                # (x, y) of the answer to come
        self.spans, self.since = [], 0

    def put(self, t, spans):
        self.queue = []
        for m, ns in spans:
            self.queue.append((t, m))
            t += ns
        self.queue.append((t, 0))
        self.next = self.queue[0][0]

    def step(self, now, changes, wake):
        drive = {}
        if wake and self.next == now and not self.queue and self.index < len(self.cases):
            case = self.cases[self.index]
            self.index += 1
            self.wait = None
            self.put(now, case.spans)
            if case.valid:
                self.s, y = operate(self.s, case.x)
                self.wait = case, y
        if wake and self.queue and self.queue[0][0] == now:
            _, m = self.queue.pop(0)
            drive = {w: 0 if m >> i & 1 else None for i, w in enumerate(WIRES) if (m ^ self.low) >> i & 1}
            self.low = m
            self.next = self.queue[0][0] if self.queue else None
            if not self.queue:
                self.spans, self.since = [], None
        if changes:
            old = self.bus
            for w, v in changes.items():
                bit = 1 << WIRES.index(w)
                self.bus = self.bus & ~bit if v else self.bus | bit
            if not self.queue and self.index < len(self.cases):
                self.next = None if self.bus else now + QUIET
            if not self.queue and self.wait:
                if self.since is not None:
                    self.spans.append((old, now - self.since))
                    if not self.bus and old == CLOSE[1] and 4200 <= self.spans[-1][1] <= 4290:
                        self.reply(now)
                self.since = now
        return drive, self.next

    def reply(self, now):
        case, y = self.wait
        self.wait = None
        z, how, delay = receipt_of(case.x, y), case.reply, self.pick(800, 12400)
        if how == "missing":
            return
        spans = good(z, 2, self.pick)
        if how in ("right", "first", "latest"):
            self.s = after_receipt(self.s, z)
            delay = {"right": delay, "first": 800, "latest": 12400}[how]
        elif how == "wrong":
            spans = good([z[0] ^ 1], 2, self.pick)
        elif how == "late":
            delay = 12500
        elif how == "early":
            delay = 700
        elif how == "leader":
            spans[0] = (1, spans[0][1])
        elif how == "alone":
            spans = spans[:1]
        elif how == "broken":
            spans = spans[:7]
        elif how == "timing":
            spans[4] = (spans[4][0], 480)
        self.put(now + delay, spans)


# ------------------------------------------------------------------ the judge
def judge(trace, end, cases):
    """Reads the whole trace against the cases. Returns the measured (delay less T, leader) of the answers."""
    mask, last, spans, seen = 0, {}, [], []
    since = 0
    for now, changes in trace:
        new = mask
        for w, v in changes.items():
            i = WIRES.index(w)
            assert now - last.get(i, -250) >= 250, "wire %s changes twice within 250 ns at %d" % (w, now)
            last[i] = now
            new = new & ~(1 << i) if v else new | 1 << i
        spans.append((mask, now - since))
        mask, since = new, now
    assert mask == 0 and end - since >= QUIET
    pos, s = 0, [1, 0, 2]
    for number, case in enumerate(cases):
        where = "request %d (%s, %d bytes)" % (number, case.kind, len(case.x))
        assert spans[pos][0] == 0 and spans[pos][1] >= QUIET, where + ": something came after the one before"
        assert spans[pos + 1:pos + 1 + len(case.spans)] == case.spans, where + ": it was disturbed"
        pos += 1 + len(case.spans)
        if not case.valid:
            continue
        x, n = case.x, len(case.x)
        s, y = operate(s, x)
        assert pos < len(spans) and spans[pos][1] < QUIET, where + ": no answer"
        delay = spans[pos][1]
        assert 1050 + 100 * (n % 4) <= delay <= 12400 + 100 * (n % 4), where + ": it starts after %d ns" % delay
        stop = next((j + 1 for j in range(pos + 1, len(spans)) if spans[j][0] == CLOSE[1] and spans[j][1] >= 4000), None)
        assert stop, where + ": no end of the answer"
        got, ws = spans[pos + 1:stop], [[]]
        assert got[0][0] == LEADER[1] and 3600 <= got[0][1] <= 3719, where + ": leader %s" % (got[0],)
        u = got[0][1] // 12
        assert got[1][0] == 0 and 2 * u <= got[1][1] <= 2 * u + 55, where + ": pause %s" % (got[1],)
        assert 4200 <= got[-1][1] <= 4290, where + ": end %s" % (got[-1],)
        for m, ns in got[2:-1]:
            if m == 15:
                assert 7 * u <= ns <= 7 * u + 55, where + ": delimiter %d" % ns
                ws.append([])
            else:
                k = ns // u
                assert 1 <= m <= 14 and 1 <= k <= 4 and ns <= k * u + 55, where + ": run %s" % ((m, ns),)
                ws[-1].append((m, k))
        assert ws.pop() == [], where + ": runs without a delimiter"
        assert unpack([turned(w, j, x, back=True) for j, w in enumerate(ws)], 1) == y, where + ": another answer"
        seen.append((delay - 100 * (n % 4), got[0][1]))
        pos = stop
        if case.reply != "missing":                     # the receipt is the requester's own
            z = receipt_of(x, y)
            if case.reply in ("right", "first", "latest"):
                s = after_receipt(s, z)
            assert spans[pos][1] < QUIET, where + ": the requester did not take the answer"
            pos += 1
            while pos < len(spans) and not (spans[pos][0] == 0 and spans[pos][1] >= QUIET):
                pos += 1
            assert pos == len(spans) or spans[pos - 1][0] != 0
    assert pos == len(spans), "more on the wires than was asked for"
    return seen


def trial(name, seed, mode="vary", phase=0, candidate=HERE / "candidate.py"):
    cases = SCENARIOS[name](seed, mode)
    trace, end = play(Requester(cases, seed, mode), candidate, WIRES, phase, limit=200_000_000)
    return judge(trace, end, cases)


# ------------------------------------------------------------------ pytest
EXAMPLE = """
REQUEST
22000/A 25600/- 26200/ABC 26680/CD 28180/ABCD 30280/C 30580/D 31180/C 31780/BC
32380/ABCD 34780/B 35980/BC 36280/C 36580/BC 36880/ABCD 39580/AC 43780/-
ANSWER
44930/B 48530/- 49130/C 49730/D 50630/C 51530/BC 52430/ABCD 54530/AC 55130/AD
56030/AC 56630/ABC 57230/ABCD 59330/BD 63530/-
RECEIPT
64330/C 67930/- 68530/AB 69730/ABC 70630/A 70930/ABC 72130/ABCD 74230/AB 74830/ABC
75430/AB 76330/AC 76930/ABCD 79030/AD 83230/-
"""


def example():
    parts, out = EXAMPLE.split(), {}
    for word in parts:
        if "/" not in word:
            out[word] = []
            continue
        t, pins = word.split("/")
        out[next(reversed(out))].append((int(t), 0 if pins == "-" else sum(1 << WIRES.index(p) for p in pins)))
    return {k: [(m, t2 - t) for (t, m), (t2, _) in zip(v, v[1:])] for k, v in out.items()}


def test_my_reading_of_the_sheet_gives_its_example():
    e = example()
    low = lambda lo, hi: lo                                                                         # noqa: E731
    ws = w_list(coded([0x15], 0), 0)
    assert e["REQUEST"] == frame([([(7, -480), (12, 5)], 7), (ws[0], 8), (ws[1], 9)], 0, low)
    s, y = operate([1, 0, 2], [0x15])
    assert (s, y) == ([23, 23, 25], [0x14])
    ws = [turned(w, j, [0x15]) for j, w in enumerate(w_list(coded(y, 1), 1))]
    assert e["ANSWER"] == frame([(w, 7) for w in ws], 1, low)
    z = receipt_of([0x15], y)
    assert z == [0x8D] and e["RECEIPT"] == good(z, 2, low) and after_receipt(s, z) == [154, 23, 25]


def test_the_example():
    cases = [Case("example", [0x15], example()["REQUEST"], True), make("ok", [1, 2, 3], random.Random(0), Pick(0, "min"))]
    trace, end = play(Requester(cases, 0, "min"), HERE / "candidate.py", WIRES)
    judge(trace, end, cases)


try:
    import pytest
except ImportError:
    pytest = None
if pytest:
    @pytest.mark.parametrize("mode,phase", [("vary", 0), ("vary", 7), ("vary", 14), ("min", 20), ("max", 3)])
    def test_forty(mode, phase):
        trial("forty", 100 + phase, mode, phase)

    @pytest.mark.parametrize("name", ["damage", "receipts", "longest", "quick"])
    @pytest.mark.parametrize("mode,phase", [("vary", 0), ("min", 7), ("max", 14)])
    def test_others(name, mode, phase):
        trial(name, 200 + phase, mode, phase)

if __name__ == "__main__":
    name, seed, mode, phase = sys.argv[1], int(sys.argv[2]), sys.argv[3], int(sys.argv[4])
    seen = trial(name, seed, mode, phase, *map(Path, sys.argv[5:6]))
    delays, leaders = zip(*seen)
    print("PASS", name, seed, mode, phase, "%d answers, start %d to %d ns (less T), leader %d to %d ns"
          % (len(seen), min(delays), max(delays), min(leaders), max(leaders)))
