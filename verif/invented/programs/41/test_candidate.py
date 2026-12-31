"""My own test of candidate.py for sheet 41, Willow Fen.

    python3 test_candidate.py                         the quick set
    python3 test_candidate.py SEED MODE PHASE [KIND]  one run of 40 requests, MODE vary, min or max

Put this file and candidate.py side by side. The repository is looked for in $MIMIC, in the current
directory and above it, and in mimic/ below them. INVENTED_VERILOG=1 runs the chip's Verilog as well.

The requester, its encoder and the judge were written from the sheet alone. The judge looks only
at what the requester saw on the wires: every mask and every duration of every answer.
"""
import os
from pathlib import Path
import random
import sys
from itertools import product

HERE = Path(__file__).resolve().parent


def repository():
    places = [os.environ.get("MIMIC", "")] if os.environ.get("MIMIC") else []
    for root in (Path.cwd(), HERE, *Path.cwd().parents, *HERE.parents):
        places += [root, root / "mimic"]
    for place in places:
        if (Path(place) / "verif/invented/play.py").is_file():
            return Path(place)
    sys.exit("set MIMIC to the repository of the chip")


sys.path.insert(0, str(repository() / "verif/invented"))
from play import play  # noqa: E402

LEADER, CLOSE, QUIET = (1, 2, 4), (5, 10, 9), 22000
ORDER = (3, 12, 5, 10, 6)
D = [t for t in product(range(1, 7), repeat=4) if 8 <= sum(t) <= 13]

# ---------------------------------------------------------------- the sheet, byte rules


def pack(x, d):
    c = 91 ^ d
    for a in x:
        c = ((c << 3 | c >> 5) ^ a ^ ((c & 7) * 29)) & 255
    return x[::2] + [c] + x[1::2]


def operate(s, x):
    s, y = list(s), []
    for a in x:
        i = (a + s[1]) % 3
        y.append(a ^ s[i])
        s[i] = (s[i] + s[(i + 1) % 3] + a * 3) & 255
    return y, s


def receipt_of(x, y):
    return (y[-1] ^ x[0] ^ len(y)) % 256


def after_receipt(s, z):
    k = z % len(s)
    s = s[k:] + s[:k]
    s[0] ^= z
    return s


# ---------------------------------------------------------------- the sheet, wire rules


def group(b, j, p, d, x=None):
    """The five runs of coded byte b at index j after byte p."""
    t = D[b ^ ((p + j + d) % 4 * 71 & 255)]
    runs = list(zip(ORDER, t + (14 - sum(t),)))
    if d == 1:
        h = x[j % len(x)] + j
        runs = [(1 + (m - 1 + h) % 14, k) for m, k in runs]
    return runs


def groups(data, d, x=None):
    return [group(b, j, data[j - 1] if j else 0, d, x) for j, b in enumerate(data)]


def ungroup(runs, j, p, d, x):
    found = [b for b in range(256) if group(b, j, p, d, x) == runs]
    return found[0] if len(found) == 1 else None


def read_answer(runs, x):
    """The payload of an answer from its exact runs [(mask, ns)], or the reason why it is wrong."""
    if len(runs) < 3 or runs[0][0] != LEADER[1] or not 3600 <= runs[0][1] <= 3719:
        return "leader"
    unit = runs[0][1] // 12

    def fits(ns, k):
        return k * unit <= ns <= k * unit + 55
    if runs[1][0] != 0 or not fits(runs[1][1], 2):
        return "gap"
    if runs[-1][0] != CLOSE[1] or not 4200 <= runs[-1][1] <= 4290:
        return "closing mask"
    data, part, p = [], [], 0
    for m, ns in runs[2:-1]:
        if m == 0:
            return "idle inside"
        if m == 15:
            if not fits(ns, 7):
                return "delimiter of %d ns" % ns
            b = ungroup(part, len(data), p, 1, x)
            if b is None:
                return "record %d" % len(data)
            data.append(b)
            part, p = [], b
        else:
            k = [k for k in range(1, 7) if fits(ns, k)]
            if not k:
                return "run of %d ns" % ns
            part.append((m, k[0]))
    n = len(data) - 1
    if part or not 1 <= n <= 32:
        return "length"
    half = (n + 1) // 2
    y = [0] * n
    y[::2], y[1::2] = data[:half], data[half + 1:]
    return y if pack(y, 1) == data else "check"


# ---------------------------------------------------------------- the requester

BETWEEN = (480, 790, 1090, 1395, 1700)      # at least 100 ns from every run a sender may choose


class Frame:
    """Builds the runs [(mask, ns)] of a request or a receipt, damaged if asked."""

    def __init__(self, r, pick):
        self.r, self.pick = r, pick

    def runs(self, unit, w):
        return [(m, k if k > 20 else self.pick(k * unit, k * unit + 55)) for m, k in w]

    def damaged(self, w):
        """A record that must not be taken: lengths above 20 are ns."""
        r, w = self.r, list(w)
        kind = r.randrange(6)
        i = r.randrange(5)
        if kind == 0:
            w[i] = (w[i][0], r.choice(BETWEEN))
        elif kind == 1:
            others = {0, 15, w[i][0], w[i - 1][0] if i else 0, w[i + 1][0] if i < 4 else 0}
            w[i] = (r.choice([m for m in range(1, 15) if m not in others]), w[i][1])
        elif kind == 2:                         # as in the sheet's example
            w = [(w[0][0] ^ 4, 480), (w[1][0], r.randint(1, 6))]
        elif kind == 3:
            w = w[:r.randint(1, 4)]
            w[-1] = (w[-1][0], max(3, w[-1][1]))
        elif kind == 4:
            w = w + [(9, r.randint(1, 6))]
        else:
            w[i] = (w[i][0], r.choice((2010, 2500, 3300)))
        return w

    def repaired(self, ws):
        """The same final records, by way of errors and repairs: [(runs, delimiter)]."""
        r, out, j = self.r, [], 0
        while j < len(ws):
            what = r.randrange(5) if j or len(ws) > 1 else r.randrange(3)
            if what == 0:
                out.append((ws[j], 7))
            elif what in (1, 2):                # k = 8, once or twice
                out.append((self.damaged(ws[j]) if what == 1 else r.choice(ws), 7))
                if r.random() < 0.3:
                    out.append((self.damaged(ws[j]), 8))
                out.append((ws[j], 8))
            elif j + 1 < len(ws):               # k = 9
                out.append((self.damaged(ws[j]), 7))
                out.append((ws[j + 1], 7))
                out.append((ws[j], 9))
                j += 1
            else:
                continue
            j += 1
        return out

    def build(self, x, d, kind="ok"):
        r, pick = self.r, self.pick
        data = pack(x, d)
        if kind == "check":
            data[r.randrange(len(data))] ^= 1 << r.randrange(8)
        head = pick(3600, 3719)
        if kind == "leader":
            head = r.choice((1500, 3000, 3500, 3819, r.randint(3819, 4100), 4000, 4250, 6000))
        unit = min(309, max(300, head // 12))
        if 3000 <= head <= 4250 and r.random() < 0.6:
            unit = head // 12
        ws = groups(data, d)
        records = [(w, 7) for w in ws]
        j = r.randrange(len(ws))
        if kind == "repair":
            records = self.repaired(ws)
            while d and all(k == 7 for _, k in records):    # forbidden in a receipt, so it must be there
                records = self.repaired(ws)
        elif kind == "five":                    # the damaged record begins with the closing mask
            records[-1:] = [([(CLOSE[d], 3)] + ws[-1][1:], 7), (ws[-1], 8)]
        elif kind == "example":                 # the way of the sheet's example
            records.insert(0, ([(ws[0][0][0] ^ 4, 480), (ws[0][1][0], ws[0][1][1])], 7))
            records[1], records[2] = (ws[1], 7), (ws[0], 9)
        elif kind == "timing":
            i = r.randrange(5)
            w = list(ws[j])
            w[i] = (w[i][0], r.choice(BETWEEN))
            records[j] = (w, 7)
        elif kind == "damage":
            records[j] = (self.damaged(ws[j]), 7)
        elif kind == "restart":                 # the target of the repair is missing
            records[0] = (ws[0], r.choice((8, 9)))
        elif kind == "restart9":
            records[1] = (ws[1], 9)
        elif kind == "sum":                     # a group whose sum is not 14
            w = list(ws[j])
            i = r.randrange(5)
            w[i] = (w[i][0], r.choice([k for k in range(1, 7) if k != w[i][1]]))
            records[j] = (w, 7)
        elif kind == "rank":                    # group 256 and higher stand for nothing
            t = r.choice(D[256:])
            records[j] = (list(zip(ORDER, t + (14 - sum(t),))), 7)
        elif kind == "one":
            records = records[:1]
        elif kind == "none":
            records = []
        body = []
        for w, k in records:
            body += self.runs(unit, w) + [(15, pick(k * unit, k * unit + 55))]
        if kind == "delimiter":
            at = [i for i, (m, _) in enumerate(body) if m == 15]
            body[r.choice(at)] = (15, r.choice((1500, 2000, 2936, 3300)))
        leader, close = (LEADER[d], head), (CLOSE[d], pick(4200, 4290))
        if kind == "colour":
            leader = (r.choice([m for m in range(1, 15) if m != LEADER[d]]), head)
        elif kind == "swapped":
            leader, close = (LEADER[2 - d], head), (CLOSE[2 - d], close[1])
        elif kind == "closing":
            close = (CLOSE[d], r.choice((2500, 4100, 4390, 5000, 9000)))
        elif kind == "closing2":
            close = (r.choice([m for m in range(1, 15) if m != CLOSE[d]]), close[1])
        gap = (0, pick(2 * unit, 2 * unit + 55))
        if kind == "gap":
            gap = (0, r.choice((300, 500, 773, 1000, 5000)))
        runs = [leader, gap, *body, close]
        if kind == "idle":                      # a pause inside, between two records
            i = r.choice([i for i, (m, _) in enumerate(runs) if m == 15])
            runs.insert(i + 1, (0, r.choice((400, 1200, 4000))))
        elif kind == "short":
            n = r.randint(2, len(runs) - 2)
            while runs[n][0] == 0:
                n += 1
            runs = runs[:n + 1]
        elif kind == "tail":                    # a record without a delimiter, then the closing mask
            w = self.runs(unit, ws[j][:r.choice((1, 2, 4))])
            runs[-1:-1] = w
        elif kind == "stub":
            runs = runs[:1]
        return runs


SILENT = ("check unknown leader short timing damage restart restart9 delimiter colour swapped closing closing2 gap idle "
          "tail sum rank one none stub").replace(" unknown", "").split()
BAD_RECEIPTS = ("missing check leader short timing damage delimiter colour swapped closing gap wrong early late "
                "repair").split()


def cases(r, kind=None, count=40):
    """[(kind, x, what the receipt is)]"""
    out = []
    for i in range(count):
        n = {0: 1, 1: 2, 3: 32, 6: 4, 9: 8, 12: 16, 20: 31}.get(i, r.randint(1, 7))
        x = [r.randrange(256) for _ in range(n)]
        k, z = "ok", "ok"
        if kind in SILENT:
            k = kind if i % 2 else r.choice(("ok", "repair"))
        elif kind in ("repair", "example", "five"):
            k = kind
        elif kind == "receipts":
            z = r.choice(BAD_RECEIPTS) if i % 2 else "ok"
        elif kind == "ok":
            pass
        else:
            q = r.random()
            if i in (1, 3, 12):
                k = "repair"
            elif q < 0.35 and i > 3:
                k = r.choice(SILENT)
            elif q < 0.6:
                k = r.choice(("repair", "example"))
        if k in ("idle", "restart9") and n < 2:
            x = x * 2
        out.append((k, x, z))
    return out


class Requester:
    def __init__(self, seed, mode="vary", kind=None, count=40, cases_=None):
        r = random.Random(seed)
        self.r = r
        self.pick = {"min": min, "max": max, "vary": r.randint}[mode]
        self.frame = Frame(r, self.pick)
        self.cases = cases_ or cases(r, kind, count)
        self.at, self.turn = QUIET, "request"
        self.index, self.queue, self.drive, self.level = 0, [], 0, 0
        self.runs, self.last = [], 0
        self.state = [6, 17, 89]
        self.errors, self.delays = [], []

    def wrong(self, text):
        self.errors.append("request %d (%s, %d bytes): %s" % (
            self.index, self.cases[self.index - 1][0], len(self.cases[self.index - 1][1]), text))

    def send(self, now, runs):
        t = now
        for m, ns in runs:
            self.queue.append((t, m))
            t += ns
        self.queue.append((t, 0))

    def step(self, now, changes, wake):
        out = {}
        if wake and not self.queue and self.at == now:
            self.at = None
            if self.turn == "receipt":
                self.send(now, self.receipt)
                self.turn = "done"
            else:
                self.finish_wait()
                if self.index == len(self.cases):
                    return {}, None
                kind, x, z = self.cases[self.index]
                self.index += 1
                self.send(now, self.frame.build(x, 0, kind))
                self.expect = None
                if kind in ("ok", "repair", "example", "five"):
                    self.expect, self.state = operate(self.state, x)
                self.x = x
                self.turn = "answer"
        if wake and self.queue and self.queue[0][0] == now:
            _, m = self.queue.pop(0)
            out = {w: 0 if m >> i & 1 else None for i, w in enumerate("ABCD") if (m ^ self.drive) >> i & 1}
            self.drive, self.own = m, now
        if changes:
            before = self.level
            for w, v in changes.items():
                bit = 1 << "ABCD".index(w)
                self.level = self.level & ~bit if v else self.level | bit
            if now != self.own:
                self.heard(now, before)
            self.last = now
            if not self.queue and self.turn != "receipt":
                self.at = None if self.level else now + QUIET + (0 if self.pick is not self.r.randint else
                                                                self.r.choice((0, 0, 0, 100, 3000, 40000)))
        if self.queue:
            return out, self.queue[0][0]
        return out, self.at

    own = -1

    def heard(self, now, before):
        """A change that the chip made."""
        if self.queue or self.turn != "answer" or self.expect is None:
            if not any("silence" in e for e in self.errors[-1:]):
                self.wrong("the chip broke the silence at %d" % now)
            return
        if not self.runs:
            self.delay = now - self.last
            self.runs.append(None)
            return
        self.runs.append((before, now - self.last))
        if self.level == 0 and len(self.runs) > 3:
            self.judge(now)

    def judge(self, now):
        runs, self.runs = self.runs[1:], []
        self.turn = "wait"
        t = 120 * (self.x[-1] % 4)
        if not 1050 + t <= self.delay <= 12000 + t:
            self.wrong("the answer came after %d ns" % self.delay)
        self.delays.append(self.delay)
        y = read_answer(runs, self.x)
        if y != self.expect:
            self.wrong("answer: %s, wanted %s" % (y, self.expect))
            return
        z, kind = receipt_of(self.x, y), self.cases[self.index - 1][2]
        if kind == "missing":
            return
        delay = {"early": 700, "late": self.r.choice((12500, 14000, 21000))}.get(kind, self.pick(800, 12400))
        sent = z ^ 32 if kind == "wrong" else z
        if kind in ("wrong", "early", "late"):
            kind = "ok"
            good = False
        else:
            good = kind == "ok"
        if good:
            self.state = after_receipt(self.state, z)
        self.receipt = self.frame.build([sent], 2, kind)
        self.turn, self.at = "receipt", now + delay

    def finish_wait(self):
        if self.turn == "answer" and self.expect is not None and self.index:
            self.wrong("no answer" if not self.runs else "the answer broke off")
        self.runs = []


def run(seed, mode="vary", phase=0, kind=None, count=40, given=None, candidate=HERE / "candidate.py"):
    requester = Requester(seed, mode, kind, count, given)
    trace, end = play(requester, candidate, "ABCD", phase, limit=100_000_000)
    fast = {}
    for t, changes in trace:
        for w in changes:
            if t - fast.get(w, -250) < 250:
                requester.errors.append("two changes of %s within 250 ns at %d" % (w, t))
            fast[w] = t
    return requester, trace


def example():
    """The worked exchange of the sheet: my encoder has to make its three frames."""
    req = [(1, 3600), (0, 600), (7, 480), (12, 1500), (15, 2100), (3, 600), (12, 300), (5, 1800), (10, 1200), (6, 300),
           (15, 2100), (3, 600), (12, 1500), (5, 1500), (10, 300), (6, 300), (15, 2700), (5, 4200)]
    ans = [(2, 3600), (0, 600), (5, 600), (14, 600), (7, 300), (12, 1200), (8, 1500), (15, 2100), (6, 300), (1, 900),
           (8, 900), (13, 1200), (9, 900), (15, 2100), (10, 4200)]
    rec = [(4, 3600), (0, 600), (3, 600), (12, 300), (5, 1500), (10, 300), (6, 1500), (15, 2100), (3, 300), (12, 300),
           (5, 1500), (10, 1500), (6, 600), (15, 2100), (9, 4200)]
    assert pack([0xFE], 0) == [0xFE, 0x73] and pack([0xEF], 1) == [0xEF, 0x07] and pack([0x10], 2) == [0x10, 0xC7]
    frame = Frame(random.Random(1), min)
    assert frame.build([0xFE], 0, "example") == req
    assert frame.build([0x10], 2) == rec
    assert read_answer(ans, [0xFE]) == [0xEF]
    y, s = operate([6, 17, 89], [0xFE])
    assert y == [0xEF] and s == [6, 100, 89] and receipt_of([0xFE], y) == 0x10
    assert after_receipt(s, 0x10) == [116, 89, 6]


def report(args):
    seed, mode, phase, kind = args
    try:
        requester, trace = run(seed, mode, phase, kind)
    except Exception as error:
        return "FAIL", args, [repr(error)], ()
    d = requester.delays
    return "FAIL" if requester.errors else "PASS", args, requester.errors[:4], (min(d), max(d)) if d else ()


def main():
    example()
    print("the worked exchange fits")
    if len(sys.argv) > 1:
        kind = sys.argv[4] if len(sys.argv) > 4 else None
        jobs = [(int(sys.argv[1]), sys.argv[2], int(sys.argv[3]), kind)]
    else:
        jobs = [(1, "vary", 0, None), (2, "vary", 7, None), (3, "vary", 14, None), (4, "min", 20, None),
                (5, "max", 0, None), (6, "vary", 3, "repair"), (7, "vary", 11, "receipts"), (8, "min", 5, "repair"),
                (9, "max", 17, "receipts")]
    from multiprocessing import Pool
    bad = 0
    with Pool(min(len(jobs), os.cpu_count() or 1)) as pool:
        for verdict, args, errors, delays in pool.imap(report, jobs):
            bad += verdict != "PASS"
            print(verdict, *args, "answers after %d to %d ns" % delays if delays else "", *errors, sep="  ", flush=True)
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
