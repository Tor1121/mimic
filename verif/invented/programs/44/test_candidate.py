"""Test of candidate.py for Dusky Aster, with a requester written from the sheet alone.

    MIMIC=path/to/mimic python3 test_candidate.py                 the worked example and a few runs
    MIMIC=path/to/mimic python3 test_candidate.py SUITE SEED MODE PHASE
    MIMIC=path/to/mimic pytest test_candidate.py

SUITE is example, forty, damage or receipts. MODE is vary, min or max. INVENTED_VERILOG=1 also runs the
Verilog. candidate.py is taken from the directory of this file. MIMIC may be left out if
the test is started inside the repository.
"""
import os
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("MIMIC", Path.cwd()))
sys.path.insert(0, str(ROOT / "verif" / "invented"))
from play import play  # noqa: E402

CANDIDATE = HERE / "candidate.py"
QUIET = 22000
T = [1, 3, 2, 6, 4, 12, 8, 9, 5, 10, 14, 7]
LEADER, CLOSE = (1, 2, 4), (5, 10, 9)


# ------------------------------------------------------------------ the sheet
def pack(x, d):
    c = 47 + d
    for a in x:
        c = ((c + a) * 13 ^ (a >> 2) ^ (c << 2)) & 255
    return x[:len(x) // 2] + [c] + x[len(x) // 2:]


def unpack(coded, d):
    if not 2 <= len(coded) <= 33:
        return None
    n = len(coded) - 1
    x = coded[:n // 2] + coded[n // 2 + 1:]
    return x if pack(x, d) == coded else None


def byte_runs(b, p, d, j):
    r = (p // 4 + d - j) % 4
    u, w = r, [(T[r], 1)]
    for i in range(4):
        u = (u + [1, -2, 3, -4][b >> 2 * i & 3]) % 12
        w.append((T[u], 1 + (u + i) % 3))
    return w


def whiten(w, x, j):
    h = x[-1] + j * j
    return [(1 + (m - 1 + h) % 14, k) for m, k in w]


def groups(coded, d, x=None):
    out, p = [], 0
    for j, b in enumerate(coded):
        w = byte_runs(b, p, d, j)
        out.append(whiten(w, x, j) if d == 1 else w)
        p = b
    return out


def frame(records, d, pick, leader=None, length=None, close=None):
    """records: (list of runs, delimiter). A run is (mask, k) or (mask, None, ns)."""
    L = length or pick(3600, 3719)
    U = min(max(L, 3600), 3719) // 12

    def span(run):
        return (run[0], run[2]) if len(run) == 3 else (run[0], pick(run[1] * U, run[1] * U + 55))
    spans = [(leader or LEADER[d], L), span((0, 2))]
    for w, end in records:
        spans += [span(r) for r in w]
        spans.append(span(end if isinstance(end, tuple) else (15, end)))
    return spans + [close or (CLOSE[d], pick(4200, 4290))]


def decode(spans, d, x=None):
    """The payload of a frame with exact times, or None. Every rule of the sheet."""
    if len(spans) < 4 or spans[0][0] != LEADER[d] or not 3600 <= spans[0][1] <= 3719:
        return None
    U = spans[0][1] // 12

    def fits(span, k):
        return k * U <= span[1] <= k * U + 55
    if spans[-1][0] != CLOSE[d] or not 4200 <= spans[-1][1] <= 4290 or spans[1][0] or not fits(spans[1], 2):
        return None
    records, w = [], []
    for span in spans[2:-1]:
        if span[0] == 0:
            return None
        if span[0] != 15:
            w.append(span)
            continue
        kind = [k for k in (7, 8, 9) if fits(span, k)]
        if not kind or not w or kind[0] != 7 and (d or not records):
            return None
        if kind[0] == 7:
            records.append(w)
        elif kind[0] == 8:
            records.insert(len(records) - 1, w)
        else:
            records[-1] = w
        w = []
    if w:
        return None
    coded, p = [], 0
    for j, w in enumerate(records):
        for b in range(256):
            want = byte_runs(b, p, d, j)
            if d == 1:
                want = whiten(want, x, j)
            if len(w) == 5 and all(m == s[0] and fits(s, k) for (m, k), s in zip(want, w)):
                coded.append(b)
                p = b
                break
        else:
            return None
    return unpack(coded, d)


class State:
    def __init__(self):
        self.s = [20, 1, 0, 3]

    def request(self, x):
        s, y = self.s, []
        for a in x:
            i = s[0] & 3
            s[i] = (s[i] + a * 7 + 1) & 255
            y.append(a ^ s[(i + 1) % 4])
            s[0] = (s[0] + 1 + (a >> 4)) & 255
        return y

    def receipt(self, z):
        k = z % 4
        self.s = self.s[k:] + self.s[:k]
        self.s[0] ^= z


# ------------------------------------------------------------------ the requester
class Requester:
    """cases: dicts with spans, gap (idle before it), x or None, and what to do with the receipt."""

    def __init__(self, cases, pick):
        self.cases, self.pick = cases, pick
        self.state, self.log = State(), []
        self.queue, self.drive, self.bus, self.last = [], 0, 0, 0
        self.at, self.heard = 0, None
        self.start(0)

    def send(self, t, spans):
        for mask, ns in spans:
            self.queue.append((t, mask))
            t += ns
        self.queue.append((t, 0))
        self.end = t

    def start(self, t):
        if self.at < len(self.cases):
            case = self.cases[self.at]
            self.at += 1
            self.send(t + case["gap"], case["spans"])
            self.now = case
            self.phase = "request"

    def fail(self, text):
        raise AssertionError("request %d (%s): %s" % (self.at, self.now["name"], text))

    def step(self, now, changes, wake):
        out = {}
        if wake and self.queue and self.queue[0][0] == now:
            mask = self.queue.pop(0)[1]
            out = {w: 0 if mask >> i & 1 else None for i, w in enumerate("ABCD") if (mask ^ self.drive) >> i & 1}
            self.drive = mask
            return out, self.alarm()
        for w, v in changes.items():
            bit = 1 << "ABCD".index(w)
            self.bus = self.bus & ~bit if v else self.bus | bit
        if changes:
            self.change(now)
        return {}, self.alarm()

    def alarm(self):
        return self.queue[0][0] if self.queue else None

    def change(self, now):
        length, self.last = now - self.last, now
        if self.queue:
            return
        if self.phase == "request":         # the last release of the request
            self.phase = "answer"
            self.request_end, self.heard = now, []
            if self.now["x"] is None:
                self.start(now)             # silence is checked by the start of the next one
            else:
                self.want = self.state.request(self.now["x"])
            return
        if self.phase == "answer":
            if not self.heard:
                delay = now - self.request_end
                extra = 150 * (len(self.now["x"]) % 3)
                if not 1050 + extra <= delay <= 12500 + extra:
                    self.fail("the answer starts after %d ns" % delay)
                self.delay = delay
                self.heard = [None]
                self.mask = self.bus
                return
            self.heard.append((self.mask, length))
            self.mask = self.bus
            if not self.bus and self.heard[-1][0] == CLOSE[1] and length > 4000:
                got = decode(self.heard[1:], 1, self.now["x"])
                if got != self.want:
                    self.fail("wrong answer %s instead of %s\n%s" % (got, self.want, self.heard[1:12]))
                self.log.append((self.delay, got))
                self.receipt(now)
            return
        if self.phase == "receipt":
            self.start(now)

    def receipt(self, now):
        y, x = self.want, self.now["x"]
        z = (5 * y[0] - x[-1] + len(x)) % 256
        how = self.now.get("receipt", "ok")
        self.phase = "receipt"
        if how == "none":
            return self.start(now)
        gap, records, options = self.pick(800, 12400), [(w, 7) for w in groups(pack([z], 2), 2)], {}
        if how == "value":
            records = [(w, 7) for w in groups(pack([z ^ 4], 2), 2)]
        elif how == "two":
            records = [(w, 7) for w in groups(pack([z, z], 2), 2)]
        elif how == "edit":
            records = [records[0], records[0], (records[1][0], 9)]
        elif how == "early":
            gap = 700
        elif how == "late":
            gap = 12500
        elif how == "leader":
            options = {"leader": 1}
        elif how == "close":
            options = {"close": (5, 4250)}
        elif how == "length":
            options = {"length": 3480}
        elif how == "width":
            m, _ = records[1][0][2]
            records[1][0][2] = (m, None, 480)
        if how == "ok":
            self.state.receipt(z)
        spans = frame(records, 2, self.pick, **options)
        if how == "cut":
            spans = spans[:-3]
        self.send(now + gap, spans)


# ------------------------------------------------------------------ the messages
def picker(mode, r):
    return {"min": min, "max": max, "vary": r.randint}[mode]


def damaged(w, r):
    """The same byte with something wrong that an edit may repair."""
    w = list(w)
    how, i = r.randrange(6), r.randrange(len(w))
    if how == 0:
        w[i] = (w[i][0], None, r.choice([470, 495, 780, 1100, 1700]))
    elif how == 1:
        near = {15, w[i][0]} | ({w[i - 1][0]} if i else set()) | ({w[i + 1][0]} if i + 1 < len(w) else set())
        w[i] = (r.choice([m for m in range(1, 15) if m not in near]), w[i][1])
    elif how == 2:
        w = w[:r.randint(1, 4)]
    elif how == 3:
        last = w[-1][0]
        w += [(m, 1) for m in ([5, 11, 5] if last != 5 else [13, 5, 13])]
    elif how == 4:
        w = [(r.choice([5, 9, 11, 13]), None, r.choice([300, 1500, 4000, 4250, 5200]))]
    else:
        w[i] = (w[i][0], 1 + w[i][1] % 3)
    return w


def repaired(x, r, much=1):
    """A valid request with edits. Built backwards from what must remain."""
    want = groups(pack(x, 0), 0)
    records, have = [], []
    for w in want:
        while r.random() < 0.3 * much:
            bad = damaged(w, r)             # a bad one and then the right one in its place
            records.append((bad, 7))
            have.append(bad)
            for _ in range(r.choice([0, 0, 1, 2])):
                records.append((damaged(w, r), 9))
            records.append((w, 9))
            have[-1] = w
            break
        else:
            records.append((w, 7))
            have.append(w)
    # turn some neighbours round: the later one first, the earlier one inserted before it
    i = 0
    while i + 1 < len(records):
        if records[i][1] == records[i + 1][1] == 7 and r.random() < 0.4 * much:
            a, b = records[i][0], records[i + 1][0]
            records[i:i + 2] = [(b, 7), (a, 8)]
            i += 2
        i += 1
    return records


BAD = ["check", "leader", "leader mask", "short", "width", "mask", "restart", "insert first", "delimiter",
       "empty", "idle", "start step", "close short", "close long", "close mask", "long", "one byte", "gap short",
       "gap long", "open", "no close", "missing run", "bad stays"]


def bad_frame(kind, r, pick):
    x = [r.randrange(256) for _ in range(r.choice([1, 1, 2, 3, 5, 9]))]
    coded = pack(x, 0)
    g = groups(coded, 0)
    rec = [(w, 7) for w in g]
    j, i = r.randrange(len(g)), r.randrange(5)
    if kind == "check":
        coded[r.randrange(len(coded))] ^= 1 << r.randrange(8)
        if unpack(coded, 0):
            return bad_frame(kind, r, pick)
        return frame([(w, 7) for w in groups(coded, 0)], 0, pick)
    if kind == "leader":
        return frame(rec, 0, pick, length=r.choice([3000, 3500, 3819, 3900, 4100, 4500]))
    if kind == "leader mask":
        return frame(rec, 0, pick, leader=r.choice([2, 4, 8, 3, 9, 5, 15]))
    if kind == "short":
        spans = frame(rec, 0, pick)
        return spans[:r.randint(1, len(spans) - 1)] if r.random() < .5 else spans[:3]
    if kind == "width":
        k = g[j][i][1]
        g[j][i] = (g[j][i][0], None, {1: r.choice([470, 500, 780, 1090]), 2: r.choice([480, 500, 780, 1090]),
                                      3: r.choice([480, 780, 800, 1090, 2300])}[k])
    if kind == "mask":
        w = g[j]
        near = {0, 15, w[i][0], w[i - 1][0] if i else 0, w[i + 1][0] if i < 4 else 0}
        w[i] = (r.choice([m for m in range(1, 15) if m not in near]), w[i][1])
    if kind == "restart":
        rec[0] = (g[0], 9)
    if kind == "insert first":
        rec[0] = (g[0], 8)
    if kind == "delimiter":
        rec[j] = (g[j], (15, None, r.choice([1000, 1900, 2000, 2936, 3000, 3300, 4245])))
    if kind == "empty":
        rec.insert(0, ([], 7))
    if kind == "idle":
        g[j].insert(r.randint(1, 5), (0, r.choice([1, 2, 3])))
    if kind == "start step":
        w = byte_runs(coded[j], (coded[j - 1] if j else 0) + 4, 0, j)
        rec[j] = (w, 7)
    if kind == "close short":
        return frame(rec, 0, pick, close=(5, r.choice([2000, 3500, 4000, 4100])))
    if kind == "close long":
        return frame(rec, 0, pick, close=(5, r.choice([4390, 4500, 6000])))
    if kind == "close mask":
        return frame(rec, 0, pick, close=(r.choice([9, 10, 4, 1, 13]), 4250))
    if kind == "long":
        return frame([(w, 7) for w in groups(pack([7] * 33, 0), 0)], 0, pick)
    if kind == "one byte":
        return frame([(w, 7) for w in groups([47], 0)], 0, pick)
    if kind in ("gap short", "gap long"):
        spans = frame(rec, 0, pick)
        spans[1] = (0, r.choice([300, 450, 500]) if kind == "gap short" else r.choice([780, 1000, 2100]))
        return spans
    if kind == "open":                      # the closing mask follows a byte without its delimiter
        spans = frame(rec, 0, pick)
        return spans[:-2] + ([(4, 400)] if spans[-3][0] == 5 else []) + spans[-1:]
    if kind == "no close":
        return frame(rec, 0, pick)[:-1]
    if kind == "missing run":
        w = g[j]
        del w[i]
        if 0 < i < len(w) and w[i][0] == w[i - 1][0]:
            del w[i]
    if kind == "bad stays":                 # damage that an insertion does not remove
        rec = [(damaged(g[0], r), 7)] + rec[1:] + [(g[-1], 8)]
    return frame(rec, 0, pick)


def forty(seed, mode):
    """Forty requests as the brief describes them: 28 good ones, 12 that get silence."""
    r, t = random.Random(seed), random.Random(seed + 1)
    pick, cases = picker(mode, t), []
    lengths = {0: 1, 1: 2, 3: 32, 5: 3, 9: 8, 12: 16, 20: 32, 28: 1, 39: 5}
    silent = r.sample([i for i in range(40) if i not in lengths], 12)
    for i in range(40):
        gap = QUIET if mode == "min" or r.random() < .6 else r.randint(QUIET, 90000)
        if i in silent:
            kind = r.choice(BAD)
            cases.append(dict(name=kind, spans=bad_frame(kind, r, pick), x=None, gap=gap))
            continue
        x = [r.randrange(256) for _ in range(lengths.get(i, r.randint(1, 7)))]
        if i == 3:
            x = [255] * 32                  # the fastest message
        repair = i % 8 == 1 or i == 39 or i == 20
        records = repaired(x, r) if repair else [(w, 7) for w in groups(pack(x, 0), 0)]
        cases.append(dict(name="repair" if repair else "ok", spans=frame(records, 0, pick), x=x, gap=gap))
    return cases


def damage(seed, mode):
    """Every kind of damage, each followed by a good message, and many repairs."""
    r = random.Random(seed)
    pick, cases = picker(mode, random.Random(seed + 1)), []
    for kind in BAD * 2:
        cases.append(dict(name=kind, spans=bad_frame(kind, r, pick), x=None, gap=QUIET))
        x = [r.randrange(256) for _ in range(r.randint(1, 4))]
        cases.append(dict(name="after " + kind, spans=frame(repaired(x, r, 2), 0, pick), x=x, gap=QUIET))
    return cases


def receipts(seed, mode):
    """Bad and missing receipts: the state keeps what the request did to it."""
    r = random.Random(seed)
    pick, cases = picker(mode, random.Random(seed + 1)), []
    kinds = ["none", "value", "two", "edit", "early", "late", "leader", "close", "length", "width", "cut"]
    for how in kinds + r.sample(kinds, len(kinds)):
        for how in (how, "ok"):
            x = [r.randrange(256) for _ in range(r.randint(1, 5))]
            cases.append(dict(name="receipt " + how, x=x, gap=QUIET, receipt=how,
                              spans=frame([(w, 7) for w in groups(pack(x, 0), 0)], 0, pick)))
    return cases


# ------------------------------------------------------------------ the judge
def run(suite, seed=0, mode="vary", phase=0):
    cases = {"forty": forty, "damage": damage, "receipts": receipts}[suite](seed, mode)
    exact_check(cases)
    requester = Requester(cases, picker(mode, random.Random(seed + 2)))
    trace, _ = play(requester, CANDIDATE, "ABCD", phase, limit=100_000_000)
    last, count = {}, sum(c["x"] is not None for c in cases)
    for t, changes in trace:
        for w in changes:
            assert t - last.get(w, -250) >= 250, "two edges of %s within 250 ns at %d" % (w, t)
            last[w] = t
    assert requester.at == len(cases) and len(requester.log) == count, "only %d answers of %d" % (
        len(requester.log), count)
    assert not requester.queue
    silence(trace, requester)
    delays = [d for d, _ in requester.log]
    return "%d requests, %d answers, start after %d to %d ns" % (len(cases), count, min(delays), max(delays))


def exact_check(cases):
    """The messages mean to the exact decoder what the generator says they mean."""
    for c in cases:
        spans = list(c["spans"])
        for a, b in zip(spans, spans[1:]):
            assert a[0] != b[0], (c["name"], spans)
        assert decode(spans, 0) == c["x"], (c["name"], spans)


def silence(trace, requester):
    """After the requester has had all its answers nothing else may be on the wires: the
    levels must be those that its own frames and the answers it accepted explain."""
    level, last, spans = 0, 0, []
    frames = []
    for t, changes in trace:
        if not level and t - last >= QUIET and spans:
            frames.append(spans)
            spans = []
        spans.append((level, t - last))
        for w, v in changes.items():
            bit = 1 << "ABCD".index(w)
            level = level & ~bit if v else level | bit
        last = t
    frames.append(spans)
    assert len(frames) == len(requester.cases), "%d exchanges" % len(frames)
    for c, got in zip(requester.cases, frames):
        sent = c["spans"]
        assert got[1:len(sent) + 1] == sent, c["name"]
        if c["x"] is None:
            assert len(got) == len(sent) + 1, "an answer to a bad request: " + c["name"]


EXAMPLE = """22000/A 25600/- 26200/ABC 26680/CD 28180/ABCD 30280/A 30580/AB 31180/C 32080/AD
32380/BCD 32980/ABCD 35380/AB 35680/BD 35980/A 36580/BCD 36880/AC 37780/ABCD
40480/AC 44680/-
45880/B 49480/- 50080/BD 50380/AD 51280/D 51880/ABC 52180/A 52480/ABCD 54580/ABD
54880/CD 55480/AB 56380/BC 56980/BCD 57280/ABCD 59380/BD 63580/-
64380/C 67980/- 68580/B 68880/BCD 69480/AB 70380/ABC 70980/A 71280/ABCD 73380/BC
73680/C 74280/AD 75180/BCD 75480/AC 76380/ABCD 78480/AD 82680/-"""


def example(phase=0):
    """The printed exchange. The device chooses its own times, so its masks are compared."""
    points = [(int(e.split("/")[0]), sum(1 << "ABCD".index(c) for c in e.split("/")[1] if c != "-"))
              for e in EXAMPLE.split()]
    spans = [(m, points[i + 1][0] - t) for i, (t, m) in enumerate(points[:-1])]
    cut1 = next(i for i, p in enumerate(points) if p[0] == 44680)
    cut2 = next(i for i, p in enumerate(points) if p[0] == 63580)
    request, answer, receipt = spans[:cut1], spans[cut1 + 1:cut2], spans[cut2 + 1:]
    assert decode(request, 0) == [0x5B] and decode(answer, 1, [0x5B]) == [0x5A] and decode(receipt, 2) == [0x68]
    state = State()
    assert state.request([0x5B]) == [0x5A] and state.s == [152, 1, 0, 3]
    state.receipt(0x68)
    assert state.s == [240, 1, 0, 3]
    requester = Requester([dict(name="example", spans=request, x=[0x5B], gap=QUIET)], min)
    trace, _ = play(requester, CANDIDATE, "ABCD", phase)
    level, masks = 0, []
    for _, changes in trace:
        for w, v in changes.items():
            bit = 1 << "ABCD".index(w)
            level = level & ~bit if v else level | bit
        masks.append(level)
    assert masks == [m for _, m in points]
    return "the printed masks, start after %d ns" % requester.log[0][0]


def test_example():
    example()


def test_forty():
    for mode, phase in (("vary", 0), ("min", 7), ("max", 14)):
        run("forty", 1, mode, phase)


def test_damage():
    run("damage", 2, "vary", 20)


def test_receipts():
    run("receipts", 3, "vary", 7)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        suite, seed, mode, phase = (sys.argv[1:] + ["0", "vary", "0"][len(sys.argv) - 2:])[:4]
        jobs = [(suite, int(seed), mode, int(phase))]
    else:
        jobs = [("example", 0, "min", 0), ("forty", 1, "vary", 0), ("forty", 2, "min", 7), ("forty", 3, "max", 14),
                ("damage", 4, "vary", 20), ("receipts", 5, "vary", 7)]
    failed = False
    for job in jobs:
        try:
            print("PASS", *job, example(job[3]) if job[0] == "example" else run(*job), flush=True)
        except (AssertionError, RuntimeError) as error:
            failed = True
            print("FAIL", *job, error, flush=True)
    sys.exit(failed)
