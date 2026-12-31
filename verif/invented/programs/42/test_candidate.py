"""Saffron Gull: a requester written from the sheet, and a judge that sees only the wires.

    python3 test_candidate.py [--repo DIR] [--candidate FILE] [--jobs N] [quick|full]

Needs the repository of the chip (`--repo`, or MIMIC, or a directory `mimic` nearby) for `play`.
With INVENTED_VERILOG=1 the Verilog runs along. pytest finds the tests as well.
"""
import argparse
from multiprocessing import Pool
import os
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
QUIET = 22000
LEAD, SEAL = (1, 2, 4), (5, 10, 9)
START = [23, 41, 62, 90]


# ------------------------------------------------------------------ the sheet
def to_runs(b, p, j, d, x=None):
    t, u, w = [3, 5, 6, 9, 10, 12], b + 97 * ((p ^ j ^ d) & 3), []
    for k in range(6, 0, -1):
        w.append((t.pop(u % k), 1 + u % 2))
        u //= k
    if d == 1:
        h = x[-1 - j % len(x)] ^ j
        w = [(1 + (m - 1 + h) % 14, k) for m, k in w]
    return w


def checksum(x, d):
    c = 17 + d
    for a in x:
        c = (c * 39 + (a ^ c) * 7 + a) & 255
    return c


def operate(s, x):
    s, y = s[:], []
    for a in x:
        u = s.pop((a ^ s[0]) & 3)
        y.append((a - u) & 255)
        s.append((u + 5 * a + 1) & 255)
    return y, s


def receipt(x, y):
    return [(3 * x[0] + y[0] + y[-1]) % 256]


def after_receipt(s, z):
    k = z[0] % len(s)
    s = s[k:] + s[:k]
    s[0] ^= z[0]
    return s


def records(x, d, request=None, spoil=0):
    out, p = [], 0
    for j, b in enumerate([checksum(x, d) ^ spoil] + x[::-1]):
        out.append((to_runs(b, p, j, d, request), 7))
        p = b
    return out


def frame(recs, d, pick, lead=None, gap=None, close=None, mask=None, seal=None):
    """[(mask, ns)]. A run or a delimiter is (mask, units), or (mask, None, ns) for a fixed time."""
    length = pick(3600, 3719) if lead is None else lead
    u = length // 12

    def run(m, k, fixed=None):
        return m, pick(k * u, k * u + 55) if fixed is None else fixed
    f = [(LEAD[d] if mask is None else mask, length), run(0, 2, gap)]
    for w, k in recs:
        f += [run(*e) for e in w]
        f.append(run(15, *k) if isinstance(k, tuple) else run(15, k))
    return f + [(SEAL[d] if seal is None else seal, pick(4200, 4290) if close is None else close)]


def parse(f, d, request=None):
    """The payload of a frame, as the sheet decides, or None."""
    if len(f) < 5 or f[0][0] != LEAD[d] or not 3600 <= f[0][1] <= 3719:
        return None
    u = f[0][1] // 12

    def fits(t, k):
        return k * u <= t <= k * u + 55
    if f[1][0] or not fits(f[1][1], 2) or f[-1][0] != SEAL[d] or not 4200 <= f[-1][1] <= 4290:
        return None
    kept, w = [], []
    for m, t in f[2:-1]:
        if m == 0:
            return None
        if m < 15:
            w.append((m, t))
            continue
        k = next((k for k in (7, 8, 9) if fits(t, k)), None)
        if k is None or not w or (d and k != 7) or len(kept) < k - 7:
            return None
        del kept[len(kept) - (k - 7):]
        kept.append(w)
        w = []
    if w or not 2 <= len(kept) <= 33:
        return None
    coded, p = [], 0
    for j, w in enumerate(kept):
        hits = [b for b in range(256) for r in (to_runs(b, p, j, d, request),)
                if len(r) == len(w) and all(m == n and fits(t, k) for (m, k), (n, t) in zip(r, w))]
        if len(hits) != 1:
            return None
        p = hits[0]
        coded.append(p)
    x = coded[:0:-1]
    return x if checksum(x, d) == coded[0] and (d < 2 or len(x) == 1) else None


# --------------------------------------------------------------- the requests
def noise(r, n=None, legal=False):
    """Runs that belong to no byte. Neighbours differ, no run is shorter than 250 ns."""
    out, last = [], 0
    for _ in range(n or r.randint(1, 9)):
        m = r.choice([m for m in range(1, 15) if m != last])
        out.append((m, r.randint(1, 2)) if legal or r.random() < .5 else (m, None, r.choice((480, 1500, 800, 1000, 3000, r.randint(250, 700)))))
        last = m
    return out


def with_repairs(recs, r):
    """The same final list, reached by detours."""
    out, good = [], 0
    for w, _ in recs:
        way = r.randrange(6)
        if way == 0:                                # a wrong record, then one that replaces it
            out += [(noise(r), 7), (w, 8)]
        elif way == 1 and good:                     # the last good one is lost as well and sent again
            out += [(noise(r), 7), (recs[good - 1][0], 9), (w, 7)]
        elif way == 2:                              # two wrong ones
            out += [(noise(r), 7), (noise(r), 7), (w, 9)]
        elif way == 3:                              # wrong three times in the same place
            out += [(noise(r), 7), (noise(r), 8), (r.choice(recs)[0][:r.randint(1, 5)], 8), (w, 8)]
        else:
            out.append((w, 7))
        good += 1
    return out


PLAIN = ("check", "unknown", "short", "timing", "restart")
RARE = ("late lead", "early lead", "lead mask", "gap long", "gap short", "close long", "close short", "close mask",
        "delimiter", "idle inside", "six and one", "five", "twice", "width", "code", "half record", "empty",
        "no records", "too many", "only the leader", "long low", "order", "short run", "nine first")


def broken(kind, x, r, pick):
    recs, options = records(x, 0), {}
    i = r.randrange(len(recs))
    w = recs[i][0]
    if kind == "check":
        recs = records(x, 0, spoil=1 << r.randrange(8))
    elif kind == "unknown":
        options["lead"] = r.choice((3900, 4000, 3480, 5000, 3000))
    elif kind == "short":
        f = frame(recs, 0, pick)
        j = r.choice((max(2, len(f) // 2), r.randint(3, len(f) - 1)))
        while not f[j - 1][0]:
            j -= 1
        return f[:j]
    elif kind == "timing":
        j = r.choice((0, r.randrange(6)))
        i = r.choice((0, i))
        recs[i][0][j] = (recs[i][0][j][0], None, r.choice((480, 480, 800, 1200)))
    elif kind == "restart":
        recs[0] = (recs[0][0], r.choice((8, 9)))
    elif kind == "nine first":
        recs[1] = (recs[1][0], 9)
    elif kind == "late lead":
        options["lead"] = 3819
    elif kind == "early lead":
        options["lead"] = 3500
    elif kind == "lead mask":
        options["mask"] = r.choice((2, 3, 4, 8, 5, 9))
    elif kind == "gap long":
        options["gap"] = r.choice((774, 900, 1500))
    elif kind == "gap short":
        options["gap"] = r.choice((500, 300))
    elif kind == "close long":
        options["close"] = r.choice((4440, 5000, 9000))
    elif kind == "close short":
        options["close"] = r.choice((4050, 3000, 600))
    elif kind == "close mask":
        options["seal"] = r.choice((9, 10, 1, 4, 7))
    elif kind == "delimiter":
        recs[i] = (w, (None, r.choice((1950, 1200, 3000, 3600, 600))))
    elif kind == "idle inside":
        w[2:2] = [(0, None, r.choice((300, 600, 2500, 6000, 15000)))]
    elif kind == "six and one":
        w.append((r.choice([m for m in range(1, 15) if m != w[-1][0]]), 1))
    elif kind == "five":
        del w[r.randrange(6)]
    elif kind == "twice":
        w.extend(w[:])
    elif kind == "width":
        j = r.randrange(6)
        w[j] = (w[j][0], 3 - w[j][1])
    elif kind == "order":
        j = r.randrange(5)
        w[j], w[j + 1] = w[j + 1], w[j]
    elif kind == "code":
        j = r.randrange(6)
        w[j] = (r.choice([m for m in range(1, 15) if m not in (w[j][0], w[j - 1][0], w[(j + 1) % 6][0])]), w[j][1])
    elif kind == "half record":
        f = frame(recs, 0, pick)
        return f[:-1] + [(3, pick(300, 355)), f[-1]]
    elif kind == "empty":
        f = frame(recs, 0, pick)
        return f[:2] + [(15, pick(2163, 2155 + 8))] + f[2:]
    elif kind == "no records":
        recs = recs[:r.randrange(2)]
    elif kind == "too many":
        x = [r.randrange(256) for _ in range(33)]
        recs = records(x, 0)
    elif kind == "only the leader":
        return [(1, pick(3600, 3719))]
    elif kind == "long low":
        w[3] = (w[3][0], None, 60000)
    elif kind == "short run":
        j = r.randrange(6)
        before, here, then = (w[j - 1][0] if j else 15 if i else 0), w[j][0], (w[j + 1][0] if j < 5 else 15)
        w[j] = (here, None, 480 if (before ^ here) & (here ^ then) else 200)    # no pin twice in 250 ns
    f = frame(recs, 0, pick, **options)
    return f


def cases(seed, mode, rare=False, count=40):
    """(kind, runs of the request, expected answer, what comes back: ok, none or bad)"""
    r = random.Random(seed)
    s = START[:]
    pick = {"min": min, "max": max, "vary": random.Random(seed ^ 0x5AFF).randint}[mode]
    sizes = {0: 1, 1: 2, 3: 32, 5: 3, 6: 4, 9: 8, 12: 16, 28: 1, 35: 1, 39: 5}
    good = {0, 1, 3, 5, 6, 8, 9, 12, 16, 24, 28, 32, 35, 39}
    bad = dict(zip(r.sample(sorted(set(range(count)) - good), 12), PLAIN * 3))
    result = []
    for i in range(count):
        x = [r.randrange(256) for _ in range(sizes.get(i, r.randint(1, 7)))]
        kind, back = "ok", "ok"
        if i in bad:
            kind = bad[i]
        elif i in (1, 8, 16, 24, 32, 39) or r.random() < .2:
            kind = "repair"
        if rare and i % 2 and i > 1:
            kind = r.choice(RARE)
        if rare and kind in ("ok", "repair") and r.random() < .3:
            back = r.choice(("none", "bad"))
        if kind == "ok":
            f = frame(records(x, 0), 0, pick)
        elif kind == "repair":
            f = frame(with_repairs(records(x, 0), r), 0, pick)
        else:
            f = broken(kind, x, r, pick)
        got = parse(f, 0)
        assert (got == x) == (kind in ("ok", "repair")), (kind, got, x)
        y = None
        if got is not None:
            y, s = operate(s, x)
            if back == "ok":
                s = after_receipt(s, receipt(x, y))
        result.append((kind, f, x, y, back))
    return result


class Requester:
    """INTERFACE.txt: step(now, changes, wake) -> (drive, next)."""

    def __init__(self, seed, mode="vary", rare=False, count=40, wait=None):
        self.cases = cases(seed, mode, rare, count)
        self.pick = {"min": min, "max": max, "vary": random.Random(seed ^ 0xFEED).randint}[mode]
        self.random = random.Random(seed ^ 77)
        self.wait = wait or (lambda: QUIET)
        self.queue, self.drive, self.low, self.old = [], 0, 0, 0
        self.next = self.wait()
        self.index = 0
        self.answer = None                  # runs heard since our own last release
        self.last = 0

    def send(self, t, runs):
        self.queue = []
        for m, ns in runs:
            self.queue.append((t, m))
            t += ns
        self.queue.append((t, 0))

    def step(self, now, changes, wake):
        drive = {}
        if wake and self.next == now:
            if not self.queue:              # quiet for long enough
                if self.index == len(self.cases):
                    self.next = None
                    return {}, None
                self.send(now, self.cases[self.index][1])
                self.index += 1
                self.answer = None
            _, mask = self.queue.pop(0)
            drive = {w: 0 if mask >> i & 1 else None for i, w in enumerate("ABCD") if (mask ^ self.drive) >> i & 1}
            self.drive = mask
            if self.queue:
                self.next = self.queue[0][0]
            else:
                kind, _, _, y, back = self.cases[self.index - 1]
                self.answer = [] if self.answer is None and y is not None else None
                self.next = None
        for w, level in changes.items():
            bit = 1 << "ABCD".index(w)
            self.low = self.low & ~bit if level else self.low | bit
        if changes:
            old, self.old = self.old, self.low
            if self.answer is not None and not self.queue:
                self.answer.append((old, now - self.last))
                self.hear(now)
            self.last = now
            if not self.queue:
                more = self.index < len(self.cases)
                self.next = now + self.wait() if not self.low and more else None
            else:
                self.next = self.queue[0][0]
        return drive, self.next

    def hear(self, now):
        a = self.answer
        if len(a) == 1:                     # our own release, seen by us as well
            return
        if self.low or not (a[-1][0] == SEAL[1] and 4200 <= a[-1][1] <= 4290):
            return
        kind, _, x, y, back = self.cases[self.index - 1]
        if parse(a[2:], 1, x) != y or back == "none":
            self.answer = None
            return
        z = receipt(x, y)
        f = frame(records(z, 2), 2, self.pick)
        if back == "bad":
            way = self.random.randrange(5)
            if way == 0:
                f = frame(records([z[0] ^ 64], 2), 2, self.pick)
            elif way == 1:
                f = frame(records(z, 2, spoil=2), 2, self.pick)
            elif way == 2:
                f = f[:self.random.randint(1, len(f) - 1)]
                if not f[-1][0]:
                    f.pop()
            elif way == 3:
                f = frame(records(z, 2), 2, self.pick, mask=1)
            else:
                f[2] = (f[2][0], 1000)
        self.send(now + self.pick(800, 12400), f)


# ------------------------------------------------------------------ the judge
def judge(trace, requester, quiet=QUIET):
    """Reads only the changes. Every exchange is what lies between two pauses."""
    groups, runs, low, last, edge = [], [], 0, 0, {}
    for t, changes in trace:
        for w, level in changes.items():
            assert t - edge.get(w, -250) >= 250, "%d: %s changes too soon" % (t, w)
            edge[w] = t
        if not low and t - last >= quiet:
            if runs:
                groups.append(runs)
            runs = []
        else:
            runs.append((low, t - last))
        for w, level in changes.items():
            bit = 1 << "ABCD".index(w)
            low = low & ~bit if level else low | bit
        last = t
    assert not low, "the wires are not free at the end"
    groups.append(runs)
    assert len(groups) == len(requester.cases), "%d exchanges, not %d" % (len(groups), len(requester.cases))
    delays = []
    for n, (runs, (kind, sent, x, y, back)) in enumerate(zip(groups, requester.cases)):
        where = "request %d (%s, %d bytes): " % (n, kind, len(x))
        assert runs[:len(sent)] == sent, where + "somebody disturbed it"
        rest = runs[len(sent):]
        if y is None:
            assert not rest, where + "an answer to nothing"
            continue
        assert rest, where + "no answer"
        spare = 95 * (len(x) % 5)
        assert not rest[0][0] and 1050 + spare <= rest[0][1] <= 12800 + spare, where + "start after %d ns" % rest[0][1]
        delays.append(rest[0][1])
        cut = next((i for i in range(1, len(rest)) if rest[i][0] == 0 and i > 2), len(rest))
        answer = rest[1:cut]
        assert parse(answer, 1, x) == y, where + "wrong answer %s, not %s" % (answer, y)
        assert bool(rest[cut:]) == (back != "none"), where + "the wrong end"
    return delays


# ------------------------------------------------------------------- the runs
def repository(given=None):
    places = [given, os.environ.get("MIMIC"), HERE / "mimic", HERE.parent / "mimic", HERE.parent / "work" / "mimic", Path.cwd()]
    for p in places:
        if p and (Path(p) / "verif" / "invented" / "play.py").is_file():
            return Path(p).resolve()
    raise SystemExit("where is the repository? --repo DIR")


def one(job):
    repo, candidate, seed, mode, phase, rare = job
    sys.path.insert(0, str(repo / "verif" / "invented"))
    from play import play
    requester = Requester(seed, mode, rare)
    trace, end = play(requester, candidate, "ABCD", phase, limit=100_000_000)
    try:
        delays = judge(trace, requester)
    except AssertionError as error:
        return job, str(error)
    return job, None if len(delays) == sum(c[3] is not None for c in requester.cases) else "answers are missing"


def jobs(repo, candidate, size):
    plain = [(s, m, p, False) for s, m, p in (
        (1, "vary", 0), (2, "vary", 7), (3, "vary", 14), (4, "min", 20), (5, "max", 7))]
    rare = [(s, m, p, True) for s, m, p in ((11, "vary", 0), (12, "min", 14), (13, "max", 20))]
    if size == "full":
        plain += [(100 + i, ("vary", "min", "max")[i % 3], (0, 7, 14, 20)[i % 4], False) for i in range(24)]
        rare += [(200 + i, ("vary", "min", "max")[i % 3], (0, 7, 14, 20)[i % 4], True) for i in range(24)]
    return [(repo, candidate, *j) for j in (plain[:2] + rare[:1] if size == "quick" else plain + rare)]


def test_the_sheets_example():
    x, s = [0x1D], START
    y, s = operate(s, x)
    assert y == [0xDF] and s == [23, 41, 90, 208]
    z = receipt(x, y)
    assert z == [0x15] and after_receipt(s, z) == [60, 90, 208, 23]
    assert [checksum(x, 0), checksum(y, 1), checksum(z, 2)] == [0x08, 0x38, 0x24]
    f = [(1, 3600), (0, 600), (7, 480), (12, 1500), (15, 2100), (3, 300), (6, 600), (5, 300), (10, 600), (9, 300),
         (12, 300), (15, 2100), (6, 300), (5, 600), (3, 300), (9, 300), (10, 300), (12, 300), (15, 2700), (3, 300),
         (6, 600), (5, 300), (10, 600), (9, 300), (12, 300), (15, 2100), (5, 4200)]
    assert parse(f, 0) == x
    for d, data in ((1, y), (2, z)):
        assert parse(frame(records(data, d, x), d, min), d, x) == data


def test_the_program():
    for job in jobs(repository(), HERE / "candidate.py", "quick"):
        assert one(job)[1] is None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("size", nargs="?", choices=("quick", "normal", "full"), default="normal")
    parser.add_argument("--repo")
    parser.add_argument("--candidate", type=Path, default=HERE / "candidate.py")
    parser.add_argument("--jobs", type=int, default=os.cpu_count())
    a = parser.parse_args()
    test_the_sheets_example()
    failed = 0
    with Pool(a.jobs) as pool:
        for job, reason in pool.imap(one, jobs(repository(a.repo), a.candidate.resolve(), a.size)):
            print("FAIL" if reason else "PASS", *job[2:5], "rare" if job[5] else "plain", reason or "", flush=True)
            failed += bool(reason)
    print("failed:", failed)
    return bool(failed)


if __name__ == "__main__":
    sys.exit(main())
