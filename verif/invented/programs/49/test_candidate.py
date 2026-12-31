"""My own test of candidate.py for sheet 49, Birch Delta. Everything here was written from the sheet.

    python3 test_candidate.py                   the standard set of runs (add --quick for one run)
    python3 test_candidate.py SEED MODE PHASE   one run, MODE is vary, min or max
    python3 test_candidate.py stress ...        the same with the shortest and longest records
    python3 test_candidate.py damage ...        every kind of damage, a good request after each
    python3 test_candidate.py rough ...         also bad and missing receipts, and pauses up to 5 ms
    pytest test_candidate.py                    the worked exchange and two short runs

It needs verif/invented/play.py of the repository. It looks for the repository in $MIMIC, in
the current directory and its parents, and beside this file. INVENTED_VERILOG=1 also runs the
Verilog (after make -C verif/replay).
"""
import os
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def repository():
    places = [Path(os.environ["MIMIC"])] if "MIMIC" in os.environ else []
    for base in (Path.cwd(), HERE):
        for p in (base, *base.parents):
            places += [p, p / "mimic"]
    for p in places:
        if (p / "verif/invented/play.py").is_file():
            return p.resolve()
    raise SystemExit("set MIMIC to the directory of the repository")


sys.path.insert(0, str(repository() / "verif/invented"))
from play import play  # noqa: E402

CANDIDATE = HERE / "candidate.py"
WIRES = "ABCD"
IDLE = 22000
SLACK = 12      # the chip looks every 41.7 ns: REPORT.md says what it cannot tell apart
LEADER, CLOSING = (1, 2, 4), (5, 10, 9)

# ---- the sheet ------------------------------------------------------------------------------


def check_byte(x, d):
    c = 229 - 51 * d
    for a in x:
        c = (c * 43 + (c ^ a) * 3 + bin(a).count("1")) % 251
    return c


def code(b, j, d, p):
    r = (j + d + bin(p).count("1")) % 4
    u = 1 + ((b + 57 * r) & 255)
    f = [1, 2, 3, 5, 8, 13, 21, 34, 55, 89, 144, 233]
    w, h = [], 12
    for i in range(11, -1, -1):
        if u >= f[i]:
            u -= f[i]
            w.append((1 + 6 * (len(w) % 2) + (h - i - 1) % 6, 1 + (h - i - 1) // 6 + 2 * (u % 3)))
            h = i
    return w


def turned(w, h):
    return [(1 + (m - 1 + h) % 14, k) for m, k in w]


def coded(x, d):
    return [check_byte(x, d)] + x[::-1]


def records(x, d, bad=0):
    out, p = [], 0
    data = coded(x, d)
    data[0] ^= bad
    for j, b in enumerate(data):
        out.append(code(b, j, d, p))
        p = b
    return out


def execute(s, x):
    y = []
    for a in x:
        i = (a >> 2) & 3
        y.append((a + sum(s) - s[i]) & 255)
        s[i] = ((s[i] << 1) ^ a ^ s[i - 1]) & 255
    return y


def after_receipt(s, z):
    k = z[0] % len(s)
    s = s[k:] + s[:k]
    s[0] ^= z[0]
    return s


def decode(runs, d, x=None):
    """The payload of a list of (mask, ns), or None. x: the request, for an answer."""
    if len(runs) < 5 or runs[0][0] != LEADER[d] or not 3600 <= runs[0][1] <= 3719:
        return None
    if runs[-1][0] != CLOSING[d] or not 4200 <= runs[-1][1] <= 4290:
        return None
    unit = runs[0][1] // 12

    def lasts(ns, k):
        return k * unit <= ns <= k * unit + 55
    if runs[1][0] != 0 or not lasts(runs[1][1], 2):
        return None
    kept, w = [], []
    for m, ns in runs[2:-1]:
        if m == 0:
            return None
        if m != 15:
            w.append((m, ns))
            continue
        if not w:
            return None
        if lasts(ns, 7):
            kept.append(w)
        elif d == 0 and lasts(ns, 8) and kept:
            kept[-1] = w
        elif d == 0 and lasts(ns, 9) and len(kept) > 1:
            kept[-2:] = [w, kept[-2]]
        else:
            return None
        w = []
    if w or not 2 <= len(kept) <= 33:
        return None
    data, p = [], 0
    for j, w in enumerate(kept):
        if d == 1:
            h = max(x) + j
            w = [(1 + (m - 1 - h) % 14, ns) if m < 15 else (m, ns) for m, ns in w]
        found = [b for b in range(256) if len(c := code(b, j, d, p)) == len(w)
                 and all(a[0] == e[0] and lasts(a[1], e[1]) for a, e in zip(w, c))]
        if len(found) != 1:
            return None
        p = found[0]
        data.append(p)
    y = data[:0:-1]
    return y if check_byte(y, d) == data[0] else None


# ---- frames, whole and damaged ----------------------------------------------------------------

class Timing:
    def __init__(self, seed, mode):
        self.r, self.mode = random.Random(seed), mode

    def __call__(self, lo, hi):
        return {"min": lo, "max": hi}.get(self.mode) or self.r.randint(lo, hi)


def frame(x, d, pick, kind="ok", r=random):
    """Runs (mask, ns). `kind` is "ok", "repair" or a damage."""
    lead = pick(3600, 3719)
    unit = lead // 12

    def last(k):
        return pick(k * unit, k * unit + 55)

    def off(k):                     # a wrong time, 100 ns and SLACK from k and from k + 1 (or k - 1)
        lo, hi = k * unit + 155 + SLACK, (k + 1) * unit - 100 - SLACK
        up = {"min": lo, "max": hi}.get(pick.mode) or r.randint(lo, hi)
        return up if k == 1 or r.random() < .6 else up - unit
    recs = records(x, d, r.randint(1, 255) if kind == "check" else 0)
    sent = [(w, 7) for w in recs]
    n = len(sent)

    def junk(damaged=True):
        w = [(r.randint(1, 14), r.randint(1, 6))]
        while len(w) < r.choice((1, 2, 4, 6, 6, 12)):
            w.append((r.choice([m for m in range(1, 15) if m != w[-1][0]]), r.randint(1, 6)))
        if damaged and r.random() < .5:
            j = r.randrange(len(w))
            w[j] = (w[j][0], -r.randint(1, 7))      # negative: a time that is no run at all
        return w
    if kind == "repair":
        # built from the end so that the final list is the right one
        sent, i = [], 0
        while i < n:
            how = r.choice("replace swap twice plain plain".split()) if i else "replace"
            if how == "replace":
                sent += [(junk(), 7), (recs[i], 8)]
            elif how == "twice":
                sent += [(junk(), 7), (junk(), 8), (recs[i], 8)]
            elif how == "swap" and i + 1 < n:
                sent += [(recs[i + 1], 7), (junk(), 7), (recs[i], 9)]
                i += 1
            else:
                sent.append((recs[i], 7))
            i += 1
    if kind == "replaced":          # right in a request, but this is for a receipt
        sent = [(junk(False), 7), (recs[0], 8), *sent[1:]]
    if kind == "missing8":
        sent[0] = (recs[0], 8)
    if kind == "missing9":
        sent[1] = (recs[1], 9)
    if kind == "erased":            # a valid list, and then one replacement too many
        sent.append((junk(False), 8))
    if kind == "long":
        sent += [(junk(False), 7)] * (34 - n)
    if kind == "few":
        sent = sent[:1]
    flat = []
    for w, k in sent:
        flat += [(m, last(k_) if k_ > 0 else off(-k_)) for m, k_ in w] + [(15, last(k))]
    body = [i for i, (m, _) in enumerate(flat) if m != 15]
    stops = [i for i, (m, _) in enumerate(flat) if m == 15]
    gap, close = (0, last(2)), (CLOSING[d], pick(4200, 4290))
    head = (LEADER[d], lead)
    if kind == "timing":
        i = r.choice(body)
        flat[i] = (flat[i][0], off(max(1, min(6, round(flat[i][1] / unit - .1)))))
    if kind == "first":             # the first run has a wrong time
        flat[0] = (flat[0][0], off(max(1, min(6, round(flat[0][1] / unit - .1)))))
    if kind == "delimiter":
        i = r.choice(stops)
        flat[i] = (15, r.choice([1200, 6 * unit, 1980, 2312, 10 * unit, 3 * unit, unit, 9000]))
    if kind == "mask":
        i = r.choice(body)
        near = {flat[i][0], flat[i + 1][0], flat[i - 1][0] if i else 0}
        flat[i] = (r.choice([m for m in range(1, 15) if m not in near]), flat[i][1])
    if kind == "group":             # the right skip in the wrong group of masks
        i = r.choice(body)
        flat[i] = (1 + (flat[i][0] + 5) % 12, flat[i][1])
        if i and flat[i - 1][0] == flat[i][0]:
            flat[0] = (14, flat[0][1])
    if kind == "idle":
        i = r.choice(body)
        flat[i] = (0, flat[i][1])
    if kind == "gap":
        gap = (0, r.choice([2 * unit + 155, 3 * unit, unit]))
    if kind == "unknown":
        head = r.choice([(1, r.randint(3900, 4400)), (1, r.randint(2700, 3400)), (8, lead), (4, lead), (2, lead),
                         (3, lead)])
    if kind == "closing":
        close = r.choice([(5, r.randint(4390, 6000)), (5, r.randint(3400, 4080)), (9, close[1]), (6, close[1])])
    if kind == "open":              # the last delimiter is missing
        flat.pop()
    runs = [head, gap, *flat, close]
    if kind == "short":
        j = r.randrange(1, len(runs) - 1)
        while not runs[j - 1][0]:
            j += 1
        runs = runs[:j]
    out = [runs[0]]                 # never the same mask twice in a row
    for m, ns in runs[1:]:
        if m == out[-1][0]:
            out[-1] = (m, out[-1][1] + ns)
        else:
            out.append((m, ns))
    return out


DAMAGE = """check unknown short timing first missing8 missing9 erased long few delimiter mask group idle
gap closing open""".split()
RECEIPTS = ["ok"] * 6 + "none wrong late check timing delimiter short gap few replaced".split()


class Requester:
    """Sends the cases one after another, checks each answer and returns the receipt."""

    def __init__(self, cases, seed=0, mode="vary", rough=False):
        self.cases, self.pick, self.r = cases, Timing(seed ^ 12389, mode), random.Random(seed ^ 77)
        self.rough = rough          # also receipts that are missing, wrong, damaged or late, and long pauses
        self.at, self.queue, self.low, self.bus, self.last = 0, [], 0, 0, 0
        self.phase, self.state, self.log, self.delays = "wait", [4, 6, 2, 7], [], []
        self.due = IDLE

    def load(self, start, runs):
        self.queue, t = [], start
        for m, ns in runs:
            self.queue.append((t, m))
            t += ns
        self.queue.append((t, 0))

    def step(self, now, changes, wake):
        drive, old = {}, self.bus
        for w, v in changes.items():
            bit = 1 << WIRES.index(w)
            self.bus = self.bus & ~bit if v else self.bus | bit
        if changes:
            self.changed(now, old)
        if wake and self.due == now and not self.queue and self.at < len(self.cases):
            kind, self.x = self.cases[self.at]
            self.at += 1
            runs = frame(self.x, 0, self.pick, kind, self.r)
            got = decode(runs, 0)
            self.y = None if got is None else execute(self.state, got)
            if (kind in ("ok", "repair")) != (got == self.x) and kind not in ("mask", "group", "check"):
                raise AssertionError("the requester's own frame is wrong: " + kind)
            self.x = got or self.x
            self.log.append((kind, len(self.x), self.y))
            self.load(now, runs)
            self.sent = runs
            self.phase = "request"
        if wake and self.queue and self.queue[0][0] == now:
            _, m = self.queue.pop(0)
            drive = {w: 0 if m >> i & 1 else None for i, w in enumerate(WIRES) if (m ^ self.low) >> i & 1}
            self.low = m
        return drive, self.queue[0][0] if self.queue else self.due if self.due and self.due > now else None

    def changed(self, now, old):
        if self.phase in ("request", "receipt"):
            if not self.queue:                      # our last release
                self.end, self.runs = now, []
                self.phase = "answer" if self.phase == "request" and self.y is not None else "wait"
        elif self.phase == "wait":
            raise AssertionError("silence expected after case %d %s" % (self.at, self.log[-1]))
        elif self.phase == "answer":
            if self.runs or not old:
                self.runs.append((old, now - self.last))
            if not self.bus and self.runs[-1][0] == CLOSING[1] and self.runs[-1][1] >= 4200:
                delay, runs = self.runs[0][1], self.runs[1:]
                shift = 90 * (self.x[0] % 6)
                assert 1050 + shift <= delay <= 12100 + shift, "answer after %d ns" % delay
                assert decode(runs, 1, self.x) == self.y, "wrong answer to case %d %s" % (self.at, self.log[-1])
                self.delays.append(delay)
                self.phase = "wait"
                z = [(3 * self.y[-1] + self.x[0] + self.x[-1]) % 256]
                how = self.r.choice(RECEIPTS) if self.rough else "ok"
                if how != "none":
                    delay = self.r.randint(12500, 21000) if how == "late" else self.pick(800, 12400)
                    if how == "ok":
                        self.state = after_receipt(self.state, z)
                    if how == "wrong":
                        z = [z[0] ^ 1 << self.r.randrange(8)]
                    self.load(now + delay, frame(z, 2, self.pick, how if how in (*DAMAGE, "replaced") else "ok", self.r))
                    self.phase = "receipt"
        self.last = now
        more = self.at < len(self.cases) or self.phase == "answer"
        pause = self.r.choice((0, 0, 0, self.r.randint(0, 4000), 1_000_000, 5_000_000)) if self.rough else 0
        self.due = None if self.bus or not more or self.queue else now + IDLE + pause


def judge(cases, trace, log):
    """From the wires alone: every answer is there, is right, and nobody else spoke."""
    level, low, last, frames, runs = dict.fromkeys(WIRES, 1), 0, 0, [], []
    recent = {}
    for t, changes in trace:
        for w in changes:
            assert t - recent.get(w, -250) >= 250, "edges of %s too close at %d" % (w, t)
            recent[w] = t
        if not low and t - last >= IDLE:
            frames.append([])
        else:
            frames[-1].append((low, t - last))
        level.update(changes)
        low, last = sum(1 << i for i, w in enumerate(WIRES) if not level[w]), t
    assert not low and len(frames) == len(cases), "%d exchanges for %d requests" % (len(frames), len(cases))
    s = [4, 6, 2, 7]

    def cut(f, mask):
        for i, (m, ns) in enumerate(f):
            if m == mask and 4200 <= ns <= 4290 and (i + 1 == len(f) or f[i + 1][0] == 0):
                return f[:i + 1], f[i + 1:]
        return f, []
    for n, (f, (kind, _, y)) in enumerate(zip(frames, log), 1):
        request, rest = cut(f, 5)
        x = decode(request, 0)
        if x is None:
            assert y is None and not rest, "request %d, %s: silence expected" % (n, kind)
            continue
        assert execute(s, x) == y and rest, "request %d, %s: no answer" % (n, kind)
        (_, delay), rest = rest[0], rest[1:]
        answer, rest = cut(rest, 10)
        assert 1050 <= delay - 90 * (x[0] % 6) <= 11050 + 1050, "request %d: delay %d" % (n, delay)
        assert decode(answer, 1, x) == y, "request %d, %s: wrong answer" % (n, kind)
        z = [(3 * y[-1] + x[0] + x[-1]) % 256]
        if rest and 800 <= rest[0][1] <= 12400 and decode(rest[1:], 2) == z:
            s = after_receipt(s, z)
    return len(log)


def cases(seed, count=40):
    """Forty requests, twelve or more of them damaged, a good one after each damage."""
    r = random.Random(seed)
    out = []
    for i in range(count):
        n = {0: 1, 1: 2, 2: 32, 7: 32, 12: 16}.get(i, r.randint(1, 7))
        x = [r.randrange(256) for _ in range(n)]
        kind = "ok"
        if i % 3 == 1 and i > 2:
            kind = r.choice(DAMAGE)
            if kind in ("missing9", "few", "long"):
                x = x[:33] or [1]
        elif i in (3, 8, 17, 24, 32, 39) or r.random() < .2:
            kind = "repair"
        out.append((kind, x))
    return out


def value_time(v):
    return sum(k for _, k in code(v, 0, 0, 0))          # r is 0 there, so u - 1 is the byte itself


def quickest(d, n, r, slow=False):
    """A payload of n bytes whose records are as short (or as long) as possible."""
    order = sorted(range(256), key=lambda v: (-1 if slow else 1) * (value_time(v) + r.random()))[:24]
    while True:
        p = r.randrange(251)                            # a guess at the check byte
        data, first = [], p
        for j in range(1, n + 1):
            v = r.choice(order)
            p = (v - 57 * ((j + d + bin(p).count("1")) % 4)) & 255
            data.append(p)
        x = data[::-1]
        if n > 8 or check_byte(x, d) == first or r.random() < .01:
            return x


def quick_answer(s, n, r):
    """A request of n bytes for which the state s gives an answer of short records."""
    s, x, want = list(s), [], None                      # want: bits set in this answer byte, modulo 4
    for i in range(n):
        best = None
        for a in range(256):
            t = list(s)
            (y,) = execute(t, [a])
            ones = bin(y).count("1") % 4
            if want in (None, ones):
                for after in range(4) if i + 1 < n else [0]:
                    v = (y + 57 * ((n - i + 1 + after) % 4)) & 255
                    cost = value_time(v) + r.random()
                    if best is None or cost < best[0]:
                        best = cost, a, t, after
        _, a, s, want = best
        x.append(a)
    return x


def stress(seed, count=24):
    """Requests and answers from the shortest and the longest records."""
    r, s, out = random.Random(seed), [4, 6, 2, 7], []
    while len(out) < count:
        i = len(out) % 4
        n = r.choice([1, 8, 32, 32])
        x = quick_answer(s, n, r) if i % 2 else quickest(0, n, r, i == 2)
        out.append(("ok", x))
        y = execute(s, x)
        s = after_receipt(s, [(3 * y[-1] + x[0] + x[-1]) % 256])
    return out


def damaged(seed):
    """Each kind of damage twice, and a good request after each."""
    r, out = random.Random(seed), []
    kinds = DAMAGE * 2
    r.shuffle(kinds)
    for kind in kinds:
        out += [(kind, [r.randrange(256) for _ in range(r.choice((1, 2, 3, 4)))]),
                (r.choice(("ok", "repair")), [r.randrange(256) for _ in range(r.choice((1, 2, 3)))])]
    return out


def run(todo, seed=0, mode="vary", phase=0, rough=False):
    requester = Requester(todo, seed, mode, rough)
    trace, _ = play(requester, CANDIDATE, WIRES, phase, limit=200_000_000)
    count = judge(todo, trace, requester.log)
    return count, len(trace), (min(requester.delays), max(requester.delays)) if requester.delays else None


# ---- the worked exchange of the sheet ----------------------------------------------------------

REQUEST = """22000/A 25600/- 26200/AB 27100/BD 27400/AB 27700/ABCD 29800/ABC 30280/CD
31780/ABCD 33880/AB 34180/AD 34480/B 35380/D 36280/B 36580/ABCD 39280/AC 43480/-"""
ANSWER = """44530/B 48130/- 48730/BD 49030/B 50530/ABD 51430/AC 51730/ABCD 53830/ABD 54730/AC
55630/ABD 57130/C 57430/ABCD 59530/BD 63730/-"""
RECEIPT = """64530/C 68130/- 68730/B 69630/D 69930/B 70230/BD 70530/ABCD 72630/B 74130/ABD
75030/AB 75930/D 76230/ABCD 78330/AD 82530/-"""


def printed(text):
    at = [(int(t), sum(1 << WIRES.index(c) for c in pins if c != "-")) for t, pins in
          (e.split("/") for e in text.split())]
    return [(m, b - a) for (a, m), (b, _) in zip(at, at[1:])]


def test_sheet():
    assert decode(printed(REQUEST), 0) == [0xF6]
    assert decode(printed(ANSWER), 1, [0xF6]) == [0x03]
    assert decode(printed(RECEIPT), 2) == [0xF5]
    s = [4, 6, 2, 7]
    assert execute(s, [0xF6]) == [3] and s == [4, 254, 2, 7]
    assert after_receipt(s, [0xF5]) == [11, 2, 7, 4]


def test_worked_exchange():
    requester = Requester([("ok", [0xF6]), ("ok", [1])])
    plain = requester.load
    requester.load = lambda t, runs: plain(t, printed(REQUEST) if requester.at == 1 and t == 22000 else runs)
    trace, _ = play(requester, CANDIDATE, WIRES)
    assert judge(requester.cases, trace, requester.log) == 2


def test_short_runs():
    for mode in ("min", "max"):
        run([("ok", [5]), ("timing", [7, 8]), ("ok", [200, 3, 9]), ("repair", [1, 2, 3])], 5, mode, 7)


def main():
    args = sys.argv[1:]
    test_sheet()
    rough = args[:1] == ["rough"]
    todo = {"stress": stress, "damage": damaged}.get(args[0] if args else "", cases)
    if rough or todo != cases:
        args = args[1:]
    if len(args) == 3:
        plan = [(int(args[0]), args[1], int(args[2]))]
    elif args == ["--quick"]:
        plan = [(1, "vary", 0)]
    else:
        plan = [(s, m, p) for s, (m, p) in enumerate([
            ("vary", 0), ("vary", 7), ("vary", 14), ("vary", 20), ("min", 0), ("min", 14), ("max", 7), ("max", 20)], 1)]
    bad = 0
    for seed, mode, phase in plan:
        try:
            print("PASS", seed, mode, phase, "%d requests, %d changes, answers after %s ns"
                  % run(todo(seed), seed, mode, phase, rough), flush=True)
        except (AssertionError, RuntimeError) as error:
            bad += 1
            print("FAIL", seed, mode, phase, error, flush=True)
    return bad


if __name__ == "__main__":
    sys.exit(main())
