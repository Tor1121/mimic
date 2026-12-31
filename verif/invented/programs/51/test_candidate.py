"""Own test for candidate.py: a requester and a judge written from the sheet, without the candidate's code.

    MIMIC=/path/to/mimic python3 test_candidate.py [--seeds 0,1,2] [--modes vary,min,max]
                                                   [--phases 0,7,14,20] [--sets mix,edge,long,every,receipt]

MIMIC is the unpacked repository (default: ./mimic, then the directories above). INVENTED_VERILOG=1 runs
the Verilog too. Each run is one power-up. `mix` has 40 requests of all kinds, `edge` damage that is
often only 100 ns away from what is legal, `long` 33-record requests at full speed whose bytes have the shortest codes,
`every` all byte values in valid exchanges, `receipt` receipts that are missing, wrong, damaged or late.
"""
import argparse
import itertools
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent


def repository():
    places = [os.environ.get("MIMIC"), HERE / "mimic", *HERE.parents]
    for place in places:
        if place and (Path(place) / "verif/invented/play.py").is_file():
            return Path(place)
    raise SystemExit("set MIMIC to the unpacked repository")


sys.path.insert(0, str(repository() / "verif/invented"))
from play import play  # noqa: E402

WIRES = "ABCD"
QUIET = 22000
LEAD, CLOSE = (1, 2, 4), (5, 10, 9)


# ------------------------------------------------------------------------------- the byte rules
def check(x, d):
    c = 27 + 17 * d
    for a in x:
        c = ((c * 33) ^ a ^ (a >> 3) ^ (c >> 4)) & 255
    return c


def pack(x, d):
    n = len(x)
    return x[:n // 2] + [check(x, d)] + x[n // 2:]


def byte_runs(b, j, p, d):
    r = (p ^ (p >> 4) ^ j ^ d) % 4
    t = [((b >> (2 * i)) + r + i) % 4 for i in range(4)]
    w = []
    for h in sorted(set(t)):
        m = sum(1 << i for i in range(4) if t[i] == h)
        w += ([(3, h + 1), (12, 6)] if m == 15 else [(m, h + 1)])
    return w


def records(x, d):
    result, p = [], 0
    for j, b in enumerate(pack(x, d)):
        result.append(byte_runs(b, j, p, d))
        p = b
    return result


class Operation:
    def __init__(self):
        self.s = [32, 8, 4]

    def request(self, x):
        s, y = self.s, []
        for a in x:
            i = (a ^ s[1]) % 3
            u = (a + s[i]) & 255
            y.append(u ^ s[i - 1])
            s[i] = (u >> 1) | ((s[i - 1] & 1) << 7)
        return y, [(5 * x[0] + (y[-1] ^ y[0])) % 256]

    def receipt(self, z):
        k = z[0] % 3
        self.s = self.s[k:] + self.s[:k]
        self.s[0] ^= z[0]


# ------------------------------------------------------------------------------- a strict receiver
def frame_runs(edges):
    """edges: (time, mask) of one frame, the last one idle -> [(mask, duration)]."""
    return [(m, b - a) for (a, m), (b, _) in zip(edges, edges[1:])]


def decode(spans, d, request=None):
    """The payload of a frame with all rules of the sheet, or None."""
    if len(spans) < 4 or spans[0][0] != LEAD[d] or not 3600 <= spans[0][1] <= 3719:
        return None
    u = spans[0][1] // 12

    def height(t):
        return next((k for k in range(1, 15) if k * u <= t <= k * u + 55), 0)
    if spans[1][0] != 0 or height(spans[1][1]) != 2:
        return None
    if spans[-1][0] != CLOSE[d] or not 4200 <= spans[-1][1] <= 4290:
        return None
    done, w = [], []
    for m, t in spans[2:-1]:
        if m == 0:
            return None
        if m != 15:
            w.append((m, height(t)))
            continue
        k = height(t)
        if not w or k not in ((7, 8, 9) if d == 0 else (7,)):
            return None
        if k == 7:
            done.append(w)
        elif len(done) < k - 7:
            return None
        else:
            done[7 - k] = w
        w = []
    if w or not 2 <= len(done) <= 33:
        return None
    data, p = [], 0
    for j, w in enumerate(done):
        if d == 1:
            h = request[0] + j * min(request)
            w = [(1 + (m - 1 - h) % 14, k) for m, k in w]
        fits = [b for b in range(256) if byte_runs(b, j, p, d) == w]
        if len(fits) != 1:
            return None
        p = fits[0]
        data.append(p)
    n = len(data) - 1
    x = data[:n // 2] + data[n // 2 + 1:]
    return x if data[n // 2] == check(x, d) else None


# ------------------------------------------------------------------------------- what is sent
class Maker:
    """Builds the runs (mask, ns) of requests. `pick(lo, hi)` chooses inside a legal range."""

    def __init__(self, rng, mode):
        self.r = rng
        self.pick = {"min": lambda a, b: a, "max": lambda a, b: b, "vary": rng.randint}[mode]

    def legal(self, runs, d=0, lead=None):
        lead = lead or self.pick(3600, 3719)
        self.u = lead // 12
        spans = [(LEAD[d], lead)] + [(m, self.span(k)) for m, k in [(0, 2)] + runs]
        return spans + [(CLOSE[d], self.pick(4200, 4290))]

    def span(self, k):
        return self.pick(k * self.u, k * self.u + 55)

    @staticmethod
    def flat(recs, ends=None):
        return [run for i, w in enumerate(recs) for run in [*w, (15, ends[i] if ends else 7)]]

    def junk(self, w):
        """Something like the record w, but not a right one."""
        r = self.r
        w = [list(run) for run in w]
        way = r.randrange(4)
        if way == 0:
            w = [list(run) for run in byte_runs(r.randrange(256), r.randrange(4), r.randrange(256), 0)]
        elif way == 1:
            w[r.randrange(len(w))][1] = r.choice([1.6, 2.5, 3.5, 5, 7, 9.3, 14, 14.5])
        elif way == 2:
            i = r.randrange(len(w))
            around = {w[i - 1][0] if i else 15, w[i + 1][0] if i + 1 < len(w) else 15}
            w[i][0] = r.choice([m for m in range(1, 15) if m not in around | {w[i][0]}])
        else:                                   # more runs than a record can have
            while len(w) < 7:
                w.append([r.choice([m for m in range(1, 15) if m != w[-1][0]]), r.choice([1, 2, 3])])
        return [tuple(run) for run in w]

    def broken(self, spans):
        """Durations given as a multiple of U that is not whole stay in the middle of the gap."""
        return spans

    def span_any(self, k):
        return self.span(k) if k == int(k) else int(k * self.u + 27)

    def request(self, kind, x):
        r, recs = self.r, records(x, 0)
        ends = [7] * len(recs)
        if kind in ("check", "after"):
            coded = pack(x, 0)
            coded[len(x) // 2] ^= 1 << r.randrange(8)
            recs, p = [], 0
            for j, b in enumerate(coded):
                recs.append(byte_runs(b, j, p, 0))
                p = b
        elif kind == "repair":                  # one or more wrong records, replaced at once
            for _ in range(r.randint(1, 3)):
                i = r.randrange(len(recs))
                if ends[i] == 7:
                    recs[i:i + 1] = [self.junk(recs[i]), recs[i]]
                    ends[i:i + 1] = [7, 8]
                else:
                    recs.insert(i, self.junk(recs[i]))
                    ends.insert(i, 8)
        elif kind == "repair9":                 # the one before the last is replaced
            i = r.randrange(len(recs) - 1)
            good = recs[i]
            recs[i] = self.junk(good)
            recs.insert(i + 2, good)
            ends.insert(i + 2, 9)
            if r.random() < .5:                 # and the last one after it
                last = recs[i + 1]
                recs[i + 1] = self.junk(last)
                recs.insert(i + 3, last)
                ends.insert(i + 3, 8)
        elif kind == "restart":                 # a repair without what it needs
            if r.random() < .5:
                ends[0] = r.choice([8, 9])
            else:
                recs.insert(1, recs[0])
                ends.insert(1, 9)
        elif kind == "left":                    # a record that is wrong and is not replaced
            i = r.randrange(len(recs))
            while True:
                bad = self.junk(recs[i])
                if bad != recs[i]:
                    break
            recs[i] = bad
            if len(x) == 32 and r.random() < .5:
                recs, ends = recs + recs[:1], ends + [7]
        elif kind == "many":                    # 34 records
            x = [r.randrange(256) for _ in range(33)]
            recs, ends = records(x, 0), [7] * 34
        elif kind == "single":
            recs, ends = recs[:1], [7]
        elif kind == "delimiter":
            ends[r.randrange(len(ends))] = r.choice([3, 5, 6, 10, 11, 14, 7.5, 8.5])
        elif kind == "empty":
            recs.insert(0, [])
            ends.insert(0, 7)

        lead = self.pick(3600, 3719)
        self.u = lead // 12
        body = [(m, self.span_any(k)) for m, k in [(0, 2)] + self.flat(recs, ends)]
        front, back = (LEAD[0], lead), (CLOSE[0], self.pick(4200, 4290))
        if kind == "unknown":
            front = r.choice([(1, 3400), (1, 3900), (1, 5200), (1, 1800), (3, lead), (2, lead), (4, lead)])
        elif kind == "gap":
            body[0] = (0, r.choice([400, 480, 800, 1000, 3000]))
        elif kind == "closing":
            back = r.choice([(5, 4000), (5, 4400), (5, 6000), (9, 4250), (10, 4250), (5, 1000), (7, 4250)])
        elif kind == "timing":                  # any run of the body
            i = r.randrange(1, len(body))
            body[i] = (body[i][0], r.choice([480, 780, 1080, 1700]))
        elif kind == "timing1":
            body[1] = (body[1][0], 480)
        elif kind == "short":
            cut = r.randrange(2, len(body))
            return [front] + body[:cut]
        elif kind == "idle":                    # idle in the body, then the rest
            i = r.randrange(2, len(body))
            body.insert(i, (0, r.choice([300, 600, 1500, 5000])))
        elif kind == "nodelimiter":
            body.pop()
        spans = [front] + body + [back]
        if kind == "after":                     # a good frame, but in the turn of one with a wrong check
            spans += [(0, 700), *self.legal(self.flat(records(x, 0)))]
        return spans


SILENT = ("check unknown short timing timing1 restart left many single delimiter empty gap closing idle "
          "nodelimiter early after").split()


# Widths that are at least 100 ns away from every legal run of every U from 300 to 309 ns, and often just that
OUTSIDE = {"run": (464, 480, 500, 773, 800, 1082, 1100, 1391, 1700), "delimiter": (500, 1391, 1700, 2000, 2936, 3500),
           "gap": (400, 773, 800, 1391), "leader": (3000, 3500, 3819, 4300), "close": (3600, 4100, 4390, 5000)}


def edge_case(maker, x, i):
    """A valid request, but for one duration out of OUTSIDE."""
    spans = maker.legal(maker.flat(records(x, 0)))
    what = sorted(OUTSIDE)[i % 5]
    body = range(2, len(spans) - 1)
    j = {"leader": 0, "gap": 1, "close": len(spans) - 1}.get(what)
    if j is None:
        j = maker.r.choice([j for j in body if (spans[j][0] == 15) == (what == "delimiter")])
    spans[j] = (spans[j][0], maker.r.choice(OUTSIDE[what]))
    return spans


class Requester:
    """step() as INTERFACE.txt has it. After a right answer it sends the receipt."""

    def __init__(self, cases, maker, choose_wait, receipts=lambda: "right"):
        self.cases, self.maker, self.wait = cases, maker, choose_wait
        self.index, self.queue, self.drive, self.bus = 0, [], 0, 0
        self.op, self.seen, self.expect = Operation(), [], None
        self.log, self.next = [], None
        self.last, self.released, self.delays, self.receipts = 0, -1, [], receipts
        self.begin(0)

    def begin(self, idle_from):
        if self.index == len(self.cases):
            self.next = None
            return
        kind, x, spans = self.cases[self.index]
        idle = 21900 if kind == "early" and self.index else QUIET + self.wait()
        self.load(idle_from + idle, spans)

    def load(self, t, spans):
        self.queue = []
        for m, dt in spans:
            self.queue.append((t, m))
            t += dt
        self.queue.append((t, 0))
        self.next = self.queue[0][0]

    def step(self, now, changes, wake):
        for w, v in changes.items():
            bit = 1 << WIRES.index(w)
            self.bus = self.bus & ~bit if v else self.bus | bit
        out = {}
        if wake and self.queue and now >= self.queue[0][0]:
            _, m = self.queue.pop(0)
            out = {w: 0 if m >> i & 1 else None for i, w in enumerate(WIRES) if (m ^ self.drive) >> i & 1}
            self.drive = m
            self.next = self.queue[0][0] if self.queue else None
            if not self.queue:
                self.sent(now)
        elif changes and not self.queue:
            self.last = now
            self.heard(now)
        elif wake and not self.queue:
            self.quiet_over(now)
        return out, self.next

    def sent(self, now):
        self.last = self.released = now
        self.next = now + self.silence()        # nothing may come unless a request was right
        if self.expect == "receipt":
            if self.right:
                self.op.receipt(self.z)
            self.expect = None
            self.log.append("ok")
            return
        kind, x, spans = self.cases[self.index]
        self.index += 1
        self.next = now + self.silence()
        self.end, self.seen = now, []
        got = first_frame(spans)
        want = decode(got, 0) if got and not (kind == "early" and self.index > 1) else None
        if (want is None) != (kind in SILENT or kind == "edge"):
            raise RuntimeError("the test itself is wrong: %s %r" % (kind, want))
        self.expect = None
        if want is not None:
            self.x = want
            self.y, self.z = self.op.request(want)
            self.expect = "answer"

    def heard(self, now):
        if now == self.released and self.bus == 0:
            return                              # my own last edge
        if self.expect != "answer":
            raise AssertionError("request %d (%s): something after it, at %d" % (
                self.index, self.cases[self.index - 1][0], now))
        self.seen.append((now, self.bus))
        self.next = now + self.silence()
        if self.bus == 0 and len(self.seen) > 3 and self.seen[-2][1] == CLOSE[1] and now - self.seen[-2][0] > 4000:
            t = 115 * (self.x[-1] % 4)
            delay = self.seen[0][0] - self.end
            if not 1050 + t <= delay <= 12300 + t:
                raise AssertionError("request %d: delay %d" % (self.index, delay))
            if decode(frame_runs(self.seen), 1, self.x) != self.y:
                raise AssertionError("request %d: wrong answer %r" % (self.index, frame_runs(self.seen)[:12]))
            self.delay = delay
            self.delays.append(delay - t)
            self.expect = "receipt"
            self.answered(now)

    def answered(self, now):
        """The receipt. Only a right one changes the state."""
        how, wait, z = self.receipts(), self.maker.pick(800, 12400), self.z
        self.right = how == "right"
        if how == "none":
            self.expect = None
            self.log.append("ok")
            return
        if how == "other":
            z = [z[0] ^ 1 << self.maker.r.randrange(8)]
        recs, ends = records(z, 2), [7, 7]
        if how == "check":
            recs[0] = byte_runs(check(z, 2) ^ 1, 0, 0, 2)
        if how == "repair":                     # only a request may be repaired
            recs, ends = [recs[0], *recs], [7, 8, 7]
        if how == "late":
            wait = 13000
        spans = self.maker.legal(self.maker.flat(recs, ends), 2)
        if how == "timing":
            spans[2] = (spans[2][0], 480)
        if how == "short":
            spans = spans[:-2]
        if how == "leader":
            spans[0] = (1, spans[0][1])
        self.load(now + wait, spans)

    def silence(self):
        early = self.index < len(self.cases) and self.cases[self.index][0] == "early"
        return QUIET - 200 if early else QUIET - 1

    def quiet_over(self, now):
        if self.expect == "answer":
            raise AssertionError("request %d (%s, %d bytes): no whole answer, %d edges" % (
                self.index, self.cases[self.index - 1][0], len(self.x), len(self.seen)))
        if self.log[-1:] != ["ok"] or len(self.log) < self.index:
            self.log.append("silence")
        self.begin(self.last)


def first_frame(spans):
    for i, (m, t) in enumerate(spans):
        after = spans[i + 1][0] if i + 1 < len(spans) else 0
        if after == 0 and m == CLOSE[0] and 4200 <= t <= 4290:
            return spans[:i + 1]
    return None


def short_codes(n):
    """A payload whose records are (nearly) all as short as a record can be: heights 1 and 2 only."""
    x = [0] * n
    for _ in range(4):                          # the check in the middle depends on all: settle
        p, coded = 0, pack(x, 0)
        for j in range(n + 1):
            if j != n // 2:
                coded[j] = next(b for b in range(256) if sum(k for _, k in byte_runs(b, j, p, 0)) == 3)
            p = coded[j]
        x = coded[:n // 2] + coded[n // 2 + 1:]
    return x


def short_answer(n):
    """A first request whose answer has only records of the shortest kind, but for the check and its neighbour."""
    op, x, p = Operation(), [], 0
    for j in range(n):
        at = j + (j >= n // 2)
        for a in range(256):
            trial = Operation()
            trial.s = list(op.s)
            y = trial.request([a])[0][0]
            if sum(k for _, k in byte_runs(y, at, p, 1)) == 3:
                break
        op, p = trial, y
        x.append(a)
    return x


def make_cases(name, maker):
    r = maker.r

    def some(n=None):
        return [r.randrange(256) for _ in range(n or r.randint(1, 7))]
    plan = []
    if name == "mix":
        kinds = ["ok"] * 5 + ["repair"] * 5 + ["repair9"] * 5 + ["ok"] * 3 + SILENT + ["restart", "left", "short"]
        r.shuffle(kinds)
        plan = [("ok", [0x34]), ("ok", some(32))] + [(k, some(32 if r.random() < .1 else None)) for k in kinds] + [("ok", some(32))]
    elif name == "edge":
        for i in range(36):
            plan.append(("edge", some(2)) if i % 6 else ("ok", some()))
    elif name == "long":
        plan = [("ok", short_answer(32)), ("ok", short_codes(32)), ("ok", some(32)), ("repair", some(32)), ("repair9", some(32)),
                ("ok", [0] * 32), ("ok", short_codes(31)), ("many", some()), ("ok", some(32)), ("ok", [255] * 32)]
    elif name == "receipt":
        plan = [("ok", some()) if r.random() < .8 else ("repair", some()) for _ in range(40)]
    elif name == "every":
        values = list(range(256))
        r.shuffle(values)
        plan = [("ok", values[i:i + 32]) for i in range(0, 256, 32)]
    cases, n = [], 0
    for kind, x in plan:
        if kind == "edge":
            spans = edge_case(maker, x, n)
            n += 1
        else:
            while True:
                spans = maker.request(kind, x)
                got = first_frame(spans)
                fine = decode(got, 0) is not None if got else False
                if kind == "early" or fine != (kind in SILENT):
                    break                       # a random change can leave a frame right: then again
        cases.append((kind, x, spans))
    return cases


def rules_of_the_wires(trace):
    last = {}
    for t, changes in trace:
        for w in changes:
            if t - last.get(w, -250) < 250:
                raise AssertionError("two edges of %s within 250 ns at %d" % (w, t))
            last[w] = t


def run(job):
    name, mode, seed, phase, candidate = job
    rng = random.Random(repr((name, mode, seed)))
    maker = Maker(rng, mode)
    cases = make_cases(name, maker)
    bad = "none other check repair late timing short leader".split()
    requester = Requester(cases, maker, (lambda: 0) if mode != "vary" else lambda: rng.choice([0, 0, rng.randint(1, 30000)]),
                          (lambda: rng.choice(["right"] * 5 + bad)) if name == "receipt" else lambda: "right")
    text = "%-5s %-4s seed %d phase %2d: " % (name, mode, seed, phase)
    try:
        trace, _ = play(requester, candidate, WIRES, phase=phase, limit=100_000_000)
        if requester.index != len(cases) or requester.log.count("ok") + requester.log.count("silence") != len(cases):
            raise AssertionError("not all requests ran: %d" % requester.index)
        rules_of_the_wires(trace)
        return True, text + "PASS, %d answered after %d to %d ns (+T), %d silent" % (
            requester.log.count("ok"), min(requester.delays), max(requester.delays), requester.log.count("silence"))
    except Exception as error:
        return False, text + "FAIL %s: %s" % (type(error).__name__, error)


def example():
    """The printed exchange of the sheet: my encoder, decoder and operation against it."""
    text = """22000/A 25600/- 26200/ABC 26680/CD 28180/ABCD 30280/D 30580/A 31180/C 32080/B
    33280/ABCD 35380/AD 35680/C 36580/B 37780/ABCD 40480/AC 44680/-
    45730/B 49330/- 49930/ABD 50530/BCD 51430/BC 52630/ABCD 54730/D 55030/BD 55930/A
    57130/ABCD 59230/BD 63430/-
    64230/C 67830/- 68430/AD 68730/BC 69330/ABCD 71430/A 71730/BC 72630/D 73830/ABCD
    75930/AD 80130/-""".split()
    edges = [(int(a), sum(1 << WIRES.index(c) for c in b if c != "-")) for a, b in (e.split("/") for e in text)]
    ends = [i for i, (t, _) in enumerate(edges) if t in (44680, 63430, 80130)]
    parts = [edges[:ends[0] + 1], edges[ends[0] + 1:ends[1] + 1], edges[ends[1] + 1:]]
    op = Operation()
    x = decode(frame_runs(parts[0]), 0)
    y, z = op.request(x)
    assert (x, y, z, op.s) == ([0x34], [0x50], [0x04], [42, 8, 4])
    assert decode(frame_runs(parts[1]), 1, x) == y and decode(frame_runs(parts[2]), 2) == z
    op.receipt(z)
    assert op.s == [12, 4, 42]
    return frame_runs(parts[0])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", default="0,1,2")
    parser.add_argument("--modes", default="vary,min,max")
    parser.add_argument("--phases", default="0,7,14,20")
    parser.add_argument("--sets", default="mix,edge,long,every,receipt")
    parser.add_argument("--candidate", default=str(HERE / "candidate.py"))
    parser.add_argument("--jobs", type=int, default=os.cpu_count())
    a = parser.parse_args()
    example()
    print("the example of the sheet: PASS")
    jobs = [(s, m, int(n), int(p), a.candidate) for s, m, n, p in itertools.product(
        a.sets.split(","), a.modes.split(","), a.seeds.split(","), a.phases.split(","))]
    bad = 0
    with ProcessPoolExecutor(a.jobs) as pool:
        for good, text in pool.map(run, jobs):
            bad += not good
            print(text, flush=True)
    print("%d runs, %d failed" % (len(jobs), bad))
    return int(bad > 0)


if __name__ == "__main__":
    sys.exit(main())
