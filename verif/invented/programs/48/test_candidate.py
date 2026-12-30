"""My own test of candidate.py: a requester written from the sheet, with the sheet's decoder in it.

    MIMIC=/path/to/mimic python3 test_candidate.py [run ...]

A run is SEED:MODE:PHASE[:KIND], for example 3:vary:7 or 3:max:0:wild. MODE is vary, min or max.
KIND is `mix` (40 requests like those the brief describes), `wild` (every kind of damage and every
kind of repair that I could think of, each followed by a good message), `fast` (long messages of
the shortest bytes) or `brief` (long answers of the shortest bytes). Without arguments: the sheet's worked exchange, then a set of runs.
MIMIC is the repository; the default is ./mimic or the directory of this file.
"""
import os
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("MIMIC") or next(
    (p for p in (HERE / "mimic", HERE, *HERE.parents) if (p / "verif/invented/play.py").exists()), HERE / "mimic"))
sys.path[:0] = [str(ROOT / "verif/invented"), str(ROOT / "sw")]
os.environ["PYTHONPATH"] = os.pathsep.join([str(ROOT / "sw"), os.environ.get("PYTHONPATH", "")])
from play import play  # noqa: E402

LEAD, CLOSE = (1, 2, 4), (5, 10, 9)


# ------------------------------------------------------------------ the sheet, page 2 and "byte to runs"
def check_byte(x, d):
    c = 53 + d
    for j, a in enumerate(x):
        c = ((c ^ a) * 17 + (j + 1) * (a >> 3) + c // 4) & 255
    return c


def coded(x, d, spoil=0):
    return x[:1] + [check_byte(x, d) ^ spoil] + x[1:]


def runs_of(b, p, d, j):
    r = (p + d + 2 * j) % 4
    t = format((b + 13 * r) & 255, "08b")
    v = "1" if t.count("1") < 4 else "0"
    w = [(9 + int(v), 1 + t.count(v))]
    return w + [(1 + i, 1 + (i + r) % 3) for i in range(8) if t[i] == v]


def turned(w, x, j):
    n = len(x)
    h = x[(3 * j + 1) % n] + n
    return [(1 + (m - 1 + h) % 14, k) for m, k in w]


def records_of(x, d, spoil=0, request=None):
    out, p = [], 0
    for j, b in enumerate(coded(x, d, spoil)):
        w = runs_of(b, p, d, j)
        out.append(turned(w, request, j) if request else w)
        p = b
    return out


def operate(s, x):
    s, y = s[:], []
    for a in x:
        i = s.index(max(s))
        u = s[i]
        y.append((a + u + 17 * i) & 255)
        s[i] = (u // 2 + a) & 255
    return s, y


def receipt_of(x, y):
    return [(x[-1] ^ y[-1] ^ (3 * len(x))) % 256]


def after_receipt(s, z):
    k = z[0] % len(s)
    s = s[k:] + s[:k]
    s[0] ^= z[0]
    return s


TABLE = {}
for _j in range(2):
    for _p in range(4):
        for _d in range(3):
            TABLE[_j, _p, _d] = {tuple(runs_of(b, _p, _d, _j)): b for b in range(256)}


def decode(spans, d, request=None):
    """The payload of a frame given as [(mask, ns)], or None. Everything on the sheet is checked."""
    if len(spans) < 4 or spans[0][0] != LEAD[d] or not 3600 <= spans[0][1] <= 3719:
        return None
    if spans[-1][0] != CLOSE[d] or not 4200 <= spans[-1][1] <= 4290:
        return None
    u = spans[0][1] // 12

    def units(ns):
        return next((k for k in range(1, 12) if k * u <= ns <= k * u + 55), None)

    if spans[1][0] or units(spans[1][1]) != 2:
        return None
    records, w = [], []
    for mask, ns in spans[2:-1]:
        if mask == 0:
            return None
        if mask < 15:
            w.append((mask, units(ns)))
            continue
        k = units(ns)
        if not w or k not in (7, 8, 9) or (k > 7 and (d or not records)):
            return None
        if k == 7:
            records.append(w)
        elif k == 8:
            records[-1] = w
        else:
            records[-1] = records[-1] + w
        w = []
    if w or not 2 <= len(records) <= 33:
        return None
    out, p = [], 0
    for j, w in enumerate(records):
        if request:
            h = request[(3 * j + 1) % len(request)] + len(request)
            w = [(1 + (m - 1 - h) % 14, k) for m, k in w]
        b = TABLE[j % 2, p % 4, d].get(tuple(w))
        if b is None:
            return None
        out.append(b)
        p = b
    x = out[:1] + out[2:]
    return x if coded(x, d) == out else None


# ------------------------------------------------------------------------------------ the requester
class Timing:
    def __init__(self, rng, mode):
        self.rng, self.mode = rng, mode

    def __call__(self, lo, hi):
        return {"min": lo, "max": hi}.get(self.mode) or self.rng.randint(lo, hi)


def frame(pieces, d, pick, lead=None, close=None, gap=None):
    """pieces: [(runs, k of the delimiter)]. A run is (mask, units) or (mask, None, ns)."""
    first = lead or pick(3600, 3719)
    u = min(max(first, 3600), 3719) // 12

    def ns(run):
        return run[2] if len(run) == 3 else pick(run[1] * u, run[1] * u + 55)

    out = [(LEAD[d], first), (0, gap or ns((0, 2)))]
    for w, k in pieces:
        out += [(run[0], ns(run)) for run in w]
        if k is not None:
            out.append((15, ns((15, k) if isinstance(k, int) else (15, *k))))
    return out + ([(CLOSE[d], close or pick(4200, 4290))] if close != 0 else [])


class Requester:
    """Plays the cases one after another, checks every answer to the nanosecond, sends receipts."""

    def __init__(self, cases, pick, name=""):
        self.cases, self.pick, self.name = list(cases), pick, name
        self.s, self.index, self.errors, self.answers, self.starts = [3, 7, 13], 0, [], 0, []
        self.mask = self.drive = 0
        self.queue, self.next = [], 22000
        self.turn = "quiet"
        self.last = 0

    def fail(self, what):
        self.errors.append("request %d (%s): %s" % (self.index, self.case[0], what))

    def send(self, t, spans):
        for mask, ns in spans:
            self.queue.append((t, mask))
            t += ns
        self.queue.append((t, 0))
        self.next = self.queue[0][0]

    def begin(self, t):
        self.finish()
        if self.index == len(self.cases):
            self.next = None
            return
        self.case = self.cases[self.index]
        self.index += 1
        kind, spans, self.receipt, _ = self.case
        self.x = decode(spans, 0)
        self.want = None
        if self.x is not None:
            self.s, self.want = operate(self.s, self.x)
        self.send(t, spans)
        self.turn = "request"

    def finish(self):
        if self.turn == "answer":
            if self.want is not None:
                self.fail("no answer, or not a whole one: %s" % self.spans)
            elif self.spans:
                self.fail("an answer to a request that must get silence")
        if self.turn == "receipt" and self.spans:
            self.fail("something after the receipt")

    def step(self, now, changes, wake):
        out = {}
        if wake and self.next == now:
            if not self.queue:
                self.begin(now)
            if self.queue:
                _, new = self.queue.pop(0)
                out = {w: 0 if new >> i & 1 else None for i, w in enumerate("ABCD") if (new ^ self.drive) >> i & 1}
                self.drive = new
                self.next = self.queue[0][0] if self.queue else None
                if not self.queue:
                    self.turn = {"request": "answer", "sending": "receipt"}[self.turn]
                    self.end, self.spans, self.last = now, [], now
                    self.start = None
        if changes:
            old = self.mask
            for w, level in changes.items():
                bit = 1 << "ABCD".index(w)
                self.mask = self.mask & ~bit if level else self.mask | bit
            if not self.queue:
                if now != self.end:
                    self.hear(now, old)
                if not self.queue:
                    gap = self.case[3]
                    self.next = None if self.mask else now + 22000 + gap
                self.last = now
        return out, self.next

    def hear(self, now, old):
        if self.start is None:
            self.start = now
            return
        self.spans.append((old, now - self.last))
        if self.mask or old != CLOSE[1] or self.turn != "answer" or not 4200 <= now - self.last <= 4290:
            return
        if self.want is None:
            return
        T, delay = 75 * (len(self.x) % 7), self.start - self.end
        y = decode(self.spans, 1, self.x)
        if not 1050 + T <= delay <= 13000 + T:
            self.fail("the answer began after %d ns" % delay)
        if y != self.want:
            self.fail("answer %s, expected %s, %s" % (y, self.want, self.spans))
            return
        self.answers += 1
        self.starts.append(delay)
        z = receipt_of(self.x, y)
        if self.receipt is None:
            self.want, self.turn = None, "receipt"
            self.spans, self.start = [], None
            return
        spans, wait = self.receipt(z, self.pick)
        if decode(spans, 2) == z and 800 <= wait <= 12400:
            self.s = after_receipt(self.s, z)
        self.turn = "sending"
        self.send(now + wait, spans)


# ------------------------------------------------------------------------------------ what it sends
def good_receipt(z, pick):
    return frame([(w, 7) for w in records_of(z, 2)], 2, pick), pick(800, 12400)


def bad_receipt(what):
    def make(z, pick):
        if what == "value":
            z = [z[0] ^ 1]
        pieces = [(w, 7) for w in records_of(z, 2, spoil=what == "check")]
        if what == "edit":
            pieces.insert(1, (pieces[0][0], 8))
        if what == "width":
            pieces[1] = ([(pieces[1][0][0][0], None, 480)] + pieces[1][0][1:], 7)
        return frame(pieces, 2, pick, lead=3900 if what == "leader" else None,
                     close=0 if what == "short" else None), pick(800, 12400)
    return make


def pieces_of(x, spoil=0):
    return [(w, 7) for w in records_of(x, 0, spoil)]


def noise(rng):
    """Runs on masks 1 to 14, many of them damaged."""
    w, last = [], None
    for _ in range(rng.randint(1, 6)):
        mask = rng.choice([m for m in range(1, 15) if m != last])
        last = mask
        w.append(rng.choice([(mask, rng.randint(1, 5)), (mask, None, 480), (mask, rng.randint(1, 3))]))
    return w


def mix(rng, pick, count=40):
    kinds = ["ok"] * count
    for i in (1, 8, 16, 24, 32, 39):
        kinds[i] = "repair"
    keep = {0, 1, 3, 5, 6, 8, 9, 12, 16, 24, 28, 32, 35, 39}
    slots = rng.sample(sorted(set(range(count)) - keep), 12)
    for i, kind in zip(slots, ["check", "unknown", "short", "restart"] + ["check", "unknown", "short", "timing"] * 2):
        kinds[i] = kind
    length = {0: 1, 1: 2, 3: 32, 5: 3, 6: 4, 9: 8, 12: 16, 28: 1, 35: 1, 39: 5}
    for i, kind in enumerate(kinds):
        x = [rng.randrange(256) for _ in range(length.get(i, rng.randint(1, 7)))]
        pieces, more = pieces_of(x, kind == "check"), {}
        if kind == "repair":
            k = rng.randrange(len(pieces))
            style = rng.randrange(3)
            if style == 0:
                pieces[k:k + 1] = [(noise(rng), 7), (pieces[k][0], 8)]
            elif style == 1:
                pieces[k:k + 1] = split(rng, pieces[k][0], 7)
            else:
                pieces[k:k + 1] = [(noise(rng), 7), (noise(rng), 9)] + split(rng, pieces[k][0], 8)
        elif kind == "unknown":
            more["lead"] = 3900
        elif kind == "timing":
            pieces[0] = ([(pieces[0][0][0][0], None, 480)] + pieces[0][0][1:], 7)
        elif kind == "restart":
            pieces[0] = (pieces[0][0], rng.choice((8, 9)))
        spans = frame(pieces, 0, pick, **more)
        if kind == "short":
            spans = spans[:max(3, len(spans) // 2)]
        yield kind, spans, good_receipt, 0


def split(rng, w, k):
    if len(w) < 2:
        return [(w, k)]
    cut = rng.randint(1, len(w) - 1)
    return [(w[:cut], k), (w[cut:], 9)]


def wild(rng, pick):
    """Damage and repair in every form, each followed by a good message. decode() says what is right."""
    x = [rng.randrange(256) for _ in range(3)]
    p = pieces_of(x)
    w0, w1 = p[0][0], p[1][0]
    head = w0[0]
    yes = [
        ("replaced twice", [(noise(rng), 7), (noise(rng), 8), (w0, 8)] + p[1:]),
        ("extended noise replaced", [(w0, 7), (noise(rng), 9), (noise(rng), 9), (w0, 8)] + p[1:]),
        ("a good one replaced by itself", [(w0, 7), (w0, 8)] + p[1:]),
        ("run by run", [([w0[0]], 7)] + [([run], 9) for run in w0[1:]] + p[1:]),
        ("the last one repaired", p[:-1] + [(noise(rng), 7), (p[-1][0], 8)]),
        ("a position first, replaced", [([(3, 1)], 7), (w0, 8)] + p[1:]),
        ("three short runs, replaced", [([(3, None, 200), (5, None, 200), (6, None, 200)], 7), (w0, 8)] + p[1:]),
        ("a long run, replaced", [([(6, None, 9000)], 7), (w0, 8)] + p[1:]),
        ("the closing mask inside a record, replaced", [([(5, None, 4250), (2, 1)], 7), (w0, 8)] + p[1:]),
        ("many runs, replaced", [([(1 + i % 14, 1) for i in range(20)], 7), (w0, 8)] + p[1:]),
        ("repair everywhere", [q for w, _ in p for q in [(noise(rng), 7), (w[:1], 8)] + [([r], 9) for r in w[1:]]]),
    ]
    no = [
        ("extended after it was whole", [(w0, 7), ([(8, 1)], 9)] + p[1:]),
        ("extended by a header", [(w0[:1], 7), (w0, 9)] + p[1:]),
        ("replaced by a rest", [(w0, 7), (w0[1:] or [(1, 1)], 8)] + p[1:]),
        ("append where extend is due", [(w0[:1], 7), (w0[1:] or [(1, 1)], 7)] + p[1:]),
        ("a header twice", [([head, (12, 1)] + w0, 7)] + p[1:]),
        ("mask 12 in a record", [(w0 + [(12, 1)], 7)] + p[1:]),
        ("delimiter of 6 units", [(w0, 6)] + p[1:]),
        ("delimiter of 10 units", [(w0, 10)] + p[1:]),
        ("delimiter of 480 ns", [(w0, (None, 480)), (w0, 8)] + p[1:]),
        ("no delimiter at the end", p[:-1] + [(p[-1][0], None)]),
        ("no record at all", []),
        ("one record", p[:1]),
        ("a delimiter first", [([], 7)] + p),
        ("idle in a record", [(w0 + [(0, 1), (8, 1)], 7), (w0, 8)] + p[1:]),
        ("idle in place of a run", [([head, (0, 2), (2, 2)], 7), (w0, 8)] + p[1:]),
        ("34 records", pieces_of([rng.randrange(256) for _ in range(33)])),
        ("wrong r", [(runs_of(coded(x, 0)[0], 1, 0, 0), 7)] + p[1:]),
        ("positions 480 ns", [([(m, None, 480) for m, _ in w0], 7)] + p[1:]),
    ]
    for d in range(1, 5):               # each run in turn: wrong mask, wrong width, too long, dropped, doubled
        r = rng.randrange(len(w1))
        run = w1[r]
        new = [[(run[0] % 14 + 1, run[1])], [(run[0], run[1] % 3 + 1)], [(run[0], run[1] + 3)], []][d - 1]
        no.append(("run %d changed %d" % (r, d), p[:1] + [((w1[:r] + new + w1[r + 1:]) or [(9, 1)], 7)] + p[2:]))
    cases = [(n, frame(q, 0, pick), good_receipt) for n, q in yes + no]
    cases += [("leader %d" % L, frame(p, 0, pick, lead=L), good_receipt) for L in (3300, 3430, 3820, 5200)]
    cases += [("gap %d" % g, frame(p, 0, pick, gap=g), good_receipt) for g in (490, 780, 1500, 7000)]
    cases += [("close %d" % c, frame(p, 0, pick, close=c), good_receipt) for c in (2000, 3900, 4400, 9000)]
    other = frame(p, 0, pick)
    cases += [("answer's leader", [(2, other[0][1])] + other[1:], good_receipt),
              ("answer's close", other[:-1] + [(10, 4250)], good_receipt),
              ("after the close another mask", other + [(9, 4250)], good_receipt),
              ("a pause of 21.8 us", other[:9] + [(0, 21800)] + other, good_receipt),
              ("a wire low for 100 us", [(4, 100000)], good_receipt),
              ("a blip", [(1, 300)], good_receipt)]
    for cut in (1, 2, 3, 5, len(other) - 1):
        cases.append(("cut after %d" % cut, [q for q in other[:cut]], good_receipt))
    for what in ("value", "check", "edit", "width", "leader", "short"):
        cases.append(("receipt: " + what, frame(pieces_of([rng.randrange(256)]), 0, pick), bad_receipt(what)))
    cases.append(("no receipt", frame(p, 0, pick), None))
    rng.shuffle(cases)
    for name, spans, receipt in cases:
        while spans[-1][0] == 0:
            spans = spans[:-1]
        yield name, spans, receipt, rng.choice((0, 0, 5000))
        after = [rng.randrange(256) for _ in range(rng.randint(1, 3))]
        yield "good, after " + name, frame(pieces_of(after), 0, pick), good_receipt, 0


def fast(rng, pick):
    """Coded bytes whose t is 00 or ff take nine units with the delimiter: nothing is faster."""
    for n in (32, 32, 20):
        for _ in range(1000):
            x, p = [], 0
            for j in range(n + 1):
                b = (rng.choice((0, 255)) - 13 * ((p + 2 * j) % 4)) & 255
                x.append(b)
                p = b
            x = x[:1] + x[2:]
            if sum(len(w) for w in records_of(x, 0)) < 45:
                break
        yield "fast %d" % n, frame(pieces_of(x), 0, pick), good_receipt, 0


def brief(rng, pick):
    """Requests chosen so that the answers are long and made of the shortest bytes."""
    s = [3, 7, 13]
    for n in (32, 32, 17):
        x, y, state = [], [], s[:]
        for i in range(n):
            j = i + 1 if i else 0                       # its place among the coded bytes
            p = y[-1] if i > 1 else 0
            b = (rng.choice((0, 255)) - 13 * ((p + 1 + 2 * j) % 4)) & 255
            k = state.index(max(state))
            x.append((b - state[k] - 17 * k) & 255)
            y.append(b)
            state[k] = (state[k] // 2 + x[-1]) & 255
        s, y2 = operate(s, x)
        assert y2 == y
        s = after_receipt(s, receipt_of(x, y))
        yield "brief answer %d" % n, frame(pieces_of(x), 0, pick), good_receipt, 0


def run(seed, mode, phase, kind="mix"):
    rng = random.Random("%s %s" % (seed, kind))
    pick = Timing(random.Random(seed ^ 12389), mode)
    cases = list({"mix": mix, "wild": wild, "fast": fast, "brief": brief}[kind](rng, pick))
    requester = Requester(cases, pick)
    trace, end = play(requester, HERE / "candidate.py", "ABCD", phase=phase)
    requester.finish()
    if requester.index != len(cases):
        requester.errors.append("only %d of %d requests were sent" % (requester.index, len(cases)))
    edge = {}
    for t, changes in trace:
        for wire in changes:
            if t - edge.get(wire, -999) < 250 and mode_ok(kind):
                requester.errors.append("wire %s changed twice within 250 ns at %d" % (wire, t))
            edge[wire] = t
    silent = sum(decode(c[1], 0) is None for c in cases)
    good = not requester.errors and requester.answers == len(cases) - silent
    print("%s seed %s %s phase %d %s: %d requests, %d answers, %d silences, answers began after %s to %s ns" % (
        "PASS" if good else "FAIL", seed, mode, phase, kind, len(cases), requester.answers, silent,
        min(requester.starts, default=0), max(requester.starts, default=0)), flush=True)
    for e in requester.errors[:5]:
        print("    ", e[:400], flush=True)
    return good


def mode_ok(kind):
    return kind == "mix"


REQUEST = """22000/A 25600/- 26200/ABC 26680/CD 28180/ABCD 30280/AD 31180/AB 32080/AC
32680/ABCD 35080/AD 36580/A 37180/B 38080/AC 38980/D 39880/ABCD 41980/AC 46180/-"""
ANSWER = """47305/B 50905/- 51505/B 52705/BD 53305/ACD 53905/BCD 54805/ABCD 56905/B 58105/D
59005/ABD 59905/ACD 60505/ABCD 62605/BD 66805/-"""
RECEIPT = """67605/C 71205/- 71805/AD 73005/C 73905/ABC 74805/D 75105/ABCD 77205/AD 78405/A
79305/AC 79605/D 79905/ABCD 82005/AD 86205/-"""


def printed(text):
    at = [(int(t), sum(1 << "ABCD".index(w) for w in m if w != "-")) for t, m in
          (e.split("/") for e in text.split())]
    return [(m, b - a) for (a, m), (b, _) in zip(at, at[1:])]


def sheet():
    """The worked exchange against this file's own reading of the sheet, then against the chip."""
    x = decode(printed(REQUEST), 0)
    s, y = operate([3, 7, 13], x)
    z = receipt_of(x, y)
    assert (x, y, z, s, after_receipt(s, z)) == ([0xD7], [6], [0xD2], [3, 7, 221], [209, 7, 221])
    assert decode(printed(ANSWER), 1, x) == y and decode(printed(RECEIPT), 2) == z
    requester = Requester([("sheet", printed(REQUEST), lambda z, pick: (printed(RECEIPT), 800), 0)], min)
    play(requester, HERE / "candidate.py", "ABCD")
    requester.finish()
    good = not requester.errors and requester.answers == 1 and requester.s == [209, 7, 221]
    print("PASS" if good else "FAIL", "the sheet's worked exchange", *requester.errors, flush=True)
    return good


if __name__ == "__main__":
    asked = sys.argv[1:]
    results = [] if asked else [sheet()]
    for item in asked or ["1:vary:0", "2:min:7", "3:max:14", "4:vary:20", "5:vary:0:wild", "6:min:0:fast", "7:min:7:brief"]:
        seed, mode, phase, *kind = item.split(":")
        results.append(run(int(seed), mode, int(phase), *kind))
    sys.exit(not all(results))
