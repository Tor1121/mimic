"""Test of program 53, Tawny Owl, with a requester written from the sheet.

    python3 test_candidate.py [REPOSITORY] [--quick]        or        pytest test_candidate.py

REPOSITORY is the unpacked mimic folder (or set MIMIC). INVENTED_VERILOG=1 runs the Verilog as well.
The coder, the judge and the damage below share nothing with candidate.py.
"""
import os
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent


def repository():
    for a in [*sys.argv[1:], os.environ.get("MIMIC", ""), HERE / "mimic", HERE.parent / "mimic",
              HERE.parent / "repo" / "mimic", Path.cwd()]:
        if a and (Path(a) / "verif/invented/play.py").is_file():
            return Path(a).resolve()
    raise SystemExit("where is the repository? Set MIMIC")


# ---- the sheet -----------------------------------------------------------------------------

LEAD, CLOSE = {0: 1, 1: 2, 2: 4}, {0: 5, 1: 10, 2: 9}
QUIET = 22000


def check_byte(x, d):
    c = 61 + 57 * d
    for a in x:
        c = (((c >> 2) | (c << 6)) ^ (a * 27) ^ (c // 2)) & 255
    return c


def pack(x, d):
    return x[::-1] + [check_byte(x, d)]


def word(b, j, p, d):
    r = (j + p + d * 3) % 4
    u = 1 if r % 2 else 4
    w = []
    for i in range(4):
        v = (b >> (2 * i)) % 4
        a = (1 << (v % 2)) | (4 << (v // 2))
        u ^= a
        w.append((u, 1 + ((v + i + r) % 5)))
    return w


def turned(m, h, back=False):
    return 1 + (m - 1 + (-h if back else h)) % 14


def words(coded, d, x=None):
    out, p = [], 0
    for j, b in enumerate(coded):
        w = word(b, j, p, d)
        if d == 1:
            h = sum(x[j % len(x):]) ^ j
            w = [(turned(m, h), k) for m, k in w]
        out.append(w)
        p = b
    return out


def decode(spans, d, x=None):
    """spans: (mask, ns) from leader to close. The payload, or None."""
    if len(spans) < 4 or spans[0][0] != LEAD[d] or not 3600 <= spans[0][1] <= 3719:
        return None
    if spans[-1][0] != CLOSE[d] or not 4200 <= spans[-1][1] <= 4290:
        return None
    u = spans[0][1] // 12

    def ok(ns, k):
        return k * u <= ns <= k * u + 55
    if spans[1][0] != 0 or not ok(spans[1][1], 2):
        return None
    done, run = [], []
    for m, ns in spans[2:-1]:
        if m == 0:
            return None
        if m != 15:
            run.append((m, ns))
            continue
        drop = [n for n, k in enumerate((7, 8, 9)) if ok(ns, k)]
        if not run or not drop or drop[0] > len(done) or (d == 1 and drop[0]):
            return None
        del done[len(done) - drop[0]:]
        done.append(run)
        run = []
    if run or not 2 <= len(done) <= 33:
        return None
    coded, p = [], 0
    for j, w in enumerate(done):
        if d == 1:
            h = sum(x[j % len(x):]) ^ j
            w = [(turned(m, h, True), ns) for m, ns in w]
        found = [b for b in range(256) if len(w) == 4 and
                 all(m == q and ok(ns, k) for (m, ns), (q, k) in zip(w, word(b, j, p, d)))]
        if len(found) != 1:
            return None
        coded += found
        p = found[0]
    payload = coded[-2::-1]
    if check_byte(payload, d) != coded[-1] or (d == 2 and len(payload) != 1):
        return None
    return payload


class State:
    def __init__(self):
        self.s = [6, 12, 3]

    def request(self, x):
        s, y = self.s, []
        for a in x:
            i = (a + s[0]) % 3
            u = s[i]
            y.append((u + 3 * a + s[1]) & 255)
            s[i] = ((u >> 1) | ((a & 1) << 7)) ^ a
        return y

    def receipt(self, z):
        k = z[0] % 3
        self.s = self.s[k:] + self.s[:k]
        self.s[0] ^= z[0]


# ---- frames, good and bad --------------------------------------------------------------------

class Choice:
    """The times: anywhere in the range, or always the shortest or longest."""

    def __init__(self, seed, mode):
        self.r, self.mode = random.Random(seed), mode

    def __call__(self, lo, hi):
        return {"min": lo, "max": hi}.get(self.mode) if self.mode != "vary" else self.r.randint(lo, hi)


def junk(r, good):
    """A damaged word."""
    w = list(good)
    how = r.randrange(7)
    i = r.randrange(4)
    if how == 0:
        w = w[:r.randint(1, 3)]
    elif how == 1:                                  # another width
        w[i] = (w[i][0], r.choice([k for k in range(1, 7) if k != w[i][1]]))
    elif how == 2:                                  # another mask
        w[i] = (r.choice([m for m in range(1, 15) if m != w[i][0]]), w[i][1])
    elif how == 3:                                  # one run more
        w.insert(r.randint(0, 4), (r.randint(1, 14), r.randint(1, 5)))
    elif how == 4:                                  # a width between two legal ones
        w[i] = (w[i][0], w[i][1] + 0.6)
    elif how == 5:
        w = [(5, r.randint(1, 5))] + w[1:]
    else:
        w = [(r.randint(1, 14), r.randint(1, 5)) for _ in range(r.randint(1, 6))]
    out = []
    for m, k in w:
        if out and out[-1][0] == m:
            m = m % 14 + 1
        out.append((m, k))
    return out


BAD = ("check", "leader long", "leader short", "leader mask", "gap", "cut", "cut early", "width", "short width", "mask",
       "swap", "tag", "restart 8", "restart 9", "delimiter 6", "delimiter 7.6", "delimiter 10", "idle inside",
       "close short", "close long", "close mask", "no delimiter", "empty", "one record", "34 records", "left damaged",
       "extra run", "close missing", "width all", "noise", "stuck low", "too soon")


def frame(x, d, pick, r=None, kind="ok", answer_to=None):
    """The runs (mask, ns) of a frame, damaged as `kind` says."""
    r = r or random.Random(0)
    if kind == "noise":                             # anything at all, for up to 150 us
        out = [(r.randint(1, 15), r.randint(260, 5000))]
        for _ in range(r.randint(1, 60)):
            out.append((r.choice([m for m in range(16) if m != out[-1][0]] + [15 - out[-1][0]]),
                        r.choice((r.randint(260, 700), r.randint(260, 5000), 2140, 3650, 4240, r.randint(260, 1600)))))
        while out[-1][0] == 0:
            out.pop()
        return out
    if kind == "stuck low":
        return [(LEAD[d], pick(3600, 3719)), (0, 640), (r.randint(1, 15), r.randint(23000, 90000))]
    if kind == "too soon":                          # a good message 22 us too early is part of the bad one
        return frame(x, d, pick, r, r.choice(("check", "cut", "noise", "no delimiter"))) + [
            (0, r.randint(300, 21900))] + frame(x, d, pick, r)
    lead = pick(3600, 3719)
    u = lead // 12
    if kind == "leader long":
        lead = r.randint(3819, 4600)
    if kind == "leader short":
        lead = r.randint(2700, 3500)

    def ns(k):
        if isinstance(k, float):                    # wrong by 100 ns or more, whatever U the leader gave
            k = int(k)
            lo, hi = {5: (1700, 1950), 7: (max(2255, 7 * u + 155), min(2330, 8 * u - 100))}.get(
                k, (k * 309 + 155, (k + 1) * 300 - 100))
            return r.randint(lo, hi)                # 2330: REPORT.md, "What does not work"
        return pick(k * u, k * u + 55)
    coded = pack(x, d)
    if kind == "check":
        coded[-1] ^= 1 << r.randrange(8)
    if kind == "one record":
        coded = coded[-1:]
    if kind == "34 records":
        coded = pack([r.randrange(256) for _ in range(33)], d)
    ws = words(coded, d, answer_to)
    if kind == "tag":                               # a good word for another place
        j = r.randrange(len(ws))
        ws[j] = word(coded[j], j + r.randint(1, 3), coded[j - 1] if j else 0, d)
    if kind == "swap" and len(ws) > 1:
        j = r.randrange(len(ws) - 1)
        ws[j], ws[j + 1] = ws[j + 1], ws[j]
    records = [[list(w), 7] for w in ws]
    j, i = r.randrange(len(records)), r.randrange(4)
    w = records[j][0]
    if kind == "width":
        w[i] = (w[i][0], w[i][1] + 0.5)
    if kind == "short width":
        w[i] = (w[i][0], w[i][1] - 1 + 0.5 if w[i][1] > 1 else 1.5)
    if kind == "width all":
        w[i] = (w[i][0], w[i][1] % 5 + 1)
    if kind == "mask":
        near = {w[i - 1][0] if i else 0, w[i + 1][0] if i < 3 else 0, w[i][0]}
        w[i] = (r.choice([m for m in range(1, 15) if m not in near]), w[i][1])
    if kind == "extra run":
        w.append((w[-1][0] % 14 + 1, r.randint(1, 5)))
    if kind == "left damaged":
        records[j][0] = junk(r, w)
        if records[j][0] == ws[j]:
            records[j][0] = w[:3]
    if kind == "restart 8":
        records[0][1] = 8
    if kind == "restart 9":
        records[min(1, len(records) - 1) if r.randrange(2) else 0][1] = 9
    if kind.startswith("delimiter"):
        records[j][1] = float(kind.split()[1]) if "." in kind else int(kind.split()[1])
    if kind == "repair":
        for _ in range(r.randint(1, 3)):
            repair(r, records, ws)
    spans = [(LEAD[d] if kind != "leader mask" else r.choice([m for m in range(2, 16) if m != LEAD[d]]), lead),
             (0, ns(2) if kind != "gap" else r.choice([ns(1), ns(3), ns(2.5), ns(1.5)]))]
    for n, (w, k) in enumerate(records):
        spans += [(m, ns(q)) for m, q in w]
        if kind != "no delimiter" or n < len(records) - 1:
            spans.append((15, ns(k)))
        if kind == "idle inside" and n == j:
            spans.append((0, r.randint(400, 4000)))
    if kind == "empty":
        spans[2:2] = [(15, ns(7))]
    end = {"close short": lambda: r.randint(1500, 4100), "close long": lambda: r.randint(4390, 6000)}.get(kind)
    spans.append((CLOSE[d] if kind != "close mask" else r.choice([m for m in range(1, 15) if m != CLOSE[d]]),
                  end() if end else pick(4200, 4290)))
    if kind == "close missing":
        spans.pop()
    if kind == "cut":
        spans = spans[:r.randint(3, len(spans) - 1)]
    if kind == "cut early":
        spans = spans[:r.choice((1, 1, 3))]
    while spans[-1][0] == 0:
        spans.pop()
    return spans


def repair(r, records, ws):
    """Damage that the frame itself takes back."""
    how, j = r.randrange(3), r.randrange(len(records))
    records_from = [k for _, k in records]
    if any(k != 7 for k in records_from):
        return
    if how == 0:                                    # one bad record, then the good one with 8
        records.insert(j, [junk(r, records[j][0]), 7])
        records[j + 1][1] = 8
    elif how == 1:                                  # two bad ones, then 9
        records.insert(j, [junk(r, records[j][0]), 7])
        records.insert(j, [junk(r, records[j + 1][0]), 7])
        records[j + 2][1] = 9
    else:                                           # bad, bad again with 8, then 8
        records.insert(j, [junk(r, records[j][0]), 7])
        records.insert(j + 1, [junk(r, records[j + 1][0]), 8])
        records[j + 2][1] = 8


def edges(at, spans):
    out = []
    for m, ns in spans:
        out.append((at, m))
        at += ns
    return out + [(at, 0)]


def separated(spans):
    """No wire may change twice within 250 ns, also in damage."""
    last, before = {}, 0
    for t, m in edges(0, spans):
        for i in range(4):
            if (m ^ before) >> i & 1:
                if t - last.get(i, -250) < 250:
                    return False
                last[i] = t
        before = m
    return True


# ---- the requester and the judge ---------------------------------------------------------------

class Requester:
    """Sends the cases (x, kind, kind of receipt, idle before), judges every answer, sends receipts."""

    def __init__(self, cases, seed=0, mode="vary"):
        self.cases, self.pick, self.r = list(cases), Choice(seed, mode), random.Random(seed + 1)
        self.state, self.now, self.level, self.queue, self.drive = State(), 0, 0, [], 0
        self.wait, self.spans, self.last, self.frame_end = None, [], 0, None
        self.results, self.phase = [], "idle"
        self.own = self.before = 0
        self.delays = []
        self.alarm = self.begin(0)

    def begin(self, quiet_since):
        if not self.cases:
            self.phase = "over"
            return None
        self.x, self.kind, self.back, idle = self.cases.pop(0)
        while True:
            spans = frame(self.x, 0, self.pick, self.r, self.kind)
            if separated(spans):
                break
        self.expect = decode(spans, 0)
        at = quiet_since + QUIET + idle
        self.queue, self.phase, self.sent = edges(at, spans), "request", spans
        return at

    def finish(self, what):
        self.results.append((self.kind, what))

    def step(self, t, changes, wake):
        for w, v in changes.items():
            b = 1 << "ABCD".index(w)
            self.level = self.level & ~b if v else self.level | b
        drive = {}
        if changes:
            if self.phase == "listen" and t != self.own:
                self.spans.append((self.before, t - self.last))
                if self.level == 0 and self.before == CLOSE[1] and 4200 <= t - self.last <= 4290:
                    self.judge(t)
                self.alarm = t + QUIET + 1 if self.phase == "listen" else self.alarm
            elif self.phase in ("silent", "after"):
                if self.queue == [] and t != self.own:
                    self.finish("noise at %d" % t)
            self.before, self.last = self.level, t
        if wake and t == self.alarm:
            if self.queue:
                _, m = self.queue.pop(0)
                drive = {w: 0 if m >> i & 1 else None for i, w in enumerate("ABCD") if (m ^ self.drive) >> i & 1}
                self.drive = m
                if self.queue:
                    self.alarm = self.queue[0][0]
                else:
                    self.own = t
                    if self.phase == "request" and self.expect is not None:
                        self.phase, self.spans, self.answer = "listen", [], self.state.request(self.expect)
                        self.alarm = t + 13300 + 80 * (self.expect[0] % 5) + 1
                    elif self.phase == "request":
                        self.phase, self.alarm = "silent", t + QUIET - 1
                    else:
                        self.phase, self.alarm = "after", t + QUIET - 1
            elif self.phase == "listen":
                self.finish("no answer")
                self.alarm = self.begin(max(t, self.last + 1))
            elif self.phase == "silent":
                self.finish("silence")
                self.alarm = self.begin(self.own)
            elif self.phase == "after":
                self.alarm = self.begin(self.own)
        return drive, self.alarm

    def judge(self, t):
        gap, spans, more = self.spans[0], self.spans[1:], 80 * (self.expect[0] % 5)
        good = gap[0] == 0 and 1050 + more <= gap[1] <= 13300 + more
        y = decode(spans, 1, self.expect) if good else None
        self.delays.append(gap[1])
        if y != self.answer:
            self.finish("wrong answer %r %r, delay %d" % (y, self.answer, gap[1]))
            self.phase, self.own, self.alarm = "after", t, t + QUIET - 1
            return
        self.finish("answer")
        z = [(7 * y[0] + self.expect[-1] + len(y)) % 256]
        if self.back is None:                       # no receipt at all
            self.phase, self.own, self.alarm = "after", t, t + QUIET - 1
            return
        delay = self.pick(800, 12400)
        if self.back == "early":
            delay = 600
        if self.back == "late":
            delay = self.r.randint(12500, 21000)
        x = [z[0] ^ 4] if self.back == "value" else z if self.back != "two" else z * 2
        kind = {"early": "ok", "late": "ok", "value": "ok", "two": "ok"}.get(self.back, self.back)
        while True:
            spans = frame(x, 2, self.pick, self.r, kind)
            if separated(spans):
                break
        if decode(spans, 2) == z and 800 <= delay <= 12400:
            self.state.receipt(z)
        self.phase, self.queue = "receipt", edges(t + delay, spans)
        self.alarm = self.queue[0][0]


def right(result):
    kind, what = result
    return what in ("answer", "silence")


def random_cases(seed, count=40, bad=12, receipts=True):
    r = random.Random(seed)
    cases = []
    for n in range(count):
        size = {0: 1, 1: 2, 3: 32, 5: 3, 9: 8, 12: 16, 20: 32}.get(n, r.randint(1, 7))
        x = [r.randrange(256) for _ in range(size)]
        kind = "ok"
        if n and r.random() < bad / count:
            kind = r.choice(BAD)
        elif r.random() < 0.35:
            kind = "repair"
        back = "ok"
        if receipts and r.random() < 0.2:
            back = r.choice([None, "early", "late", "value", "two", "repair", *BAD])
        cases.append((x, kind, back, r.choice([0, 0, r.randint(0, 9000)])))
    return cases


WORKED = """22000/A 25600/- 26200/ABC 26680/CD 28180/ABCD 30280/ABD 30880/ACD 31180/ABD 31780/ACD 32680/ABCD 34780/ACD
35680/D 36280/B 36580/C 38080/ABCD 40780/ABD 41380/ACD 41680/ABD 42280/ACD 43180/ABCD 45280/AC 49480/-"""
ANSWER = """50850/B 54450/- 55050/BC 56250/A 56850/BC 57750/C 58650/ABCD 60750/B 61650/BD 63150/C 64350/BD 65850/ABCD
67950/BD 72150/-"""
RECEIPT = """72950/C 76550/- 77150/BCD 77450/ABC 77750/B 79250/C 79850/ABCD 81950/B 83150/C 84650/B 84950/C
85550/ABCD 87650/AD 91850/-"""


def printed(text):
    e = [(int(t), sum(1 << "ABCD".index(c) for c in p if c != "-")) for t, p in (w.split("/") for w in text.split())]
    return [(m, b - a) for (a, m), (b, _) in zip(e, e[1:])]


def test_the_sheet():
    """The coder above against the exchange printed on the sheet."""
    s = State()
    assert decode(printed(WORKED), 0) == [0x72] and pack([0x72], 0) == [0x72, 0x57]
    assert s.request([0x72]) == [0x68] and s.s == [113, 12, 3]
    assert decode(printed(ANSWER), 1, [0x72]) == [0x68] and pack([0x68], 1) == [0x68, 0x5E]
    assert decode(printed(RECEIPT), 2) == [0x4B] and pack([0x4B], 2) == [0x4B, 0x55]
    s.receipt([0x4B])
    assert s.s == [58, 12, 3]


class Printed(Requester):
    """The request and the receipt of the sheet, edge for edge."""

    def __init__(self):
        super().__init__([([0x72], "ok", None, 0)])
        self.queue, self.expect = edges(QUIET, printed(WORKED)), [0x72]


def exchange(cases, seed, mode, phase):
    sys.path.insert(0, str(repository() / "verif/invented"))
    from play import play
    q = Requester(cases, seed, mode)
    count = len(q.cases) + 1
    trace, _ = play(q, HERE / "candidate.py", "ABCD", phase=phase, limit=100_000_000)
    wrong = [(n, r) for n, r in enumerate(q.results) if not right(r)]
    assert not wrong and len(q.results) == count, (seed, mode, phase, wrong[:3], len(q.results))
    return len(trace)


def test_the_printed_exchange():
    sys.path.insert(0, str(repository() / "verif/invented"))
    from play import play
    q = Printed()
    play(q, HERE / "candidate.py", "ABCD", limit=100_000_000)
    assert q.results == [("ok", "answer")]


def test_forty_requests():
    quick = "--quick" in sys.argv
    for n, (mode, phase) in enumerate([("vary", 0), ("min", 7), ("max", 14), ("vary", 20)][:1 if quick else 4]):
        print("forty requests", mode, "phase", phase, exchange(random_cases(n), n, mode, phase), "edges", flush=True)


def test_every_damage_and_a_good_message_after_it():
    r = random.Random(5)
    cases = []
    for kind in BAD:
        cases += [([r.randrange(256) for _ in range(r.randint(1, 5))], kind, "ok", 0), ([r.randrange(256)], "ok", "ok", 0)]
    print("every damage", exchange(cases, 5, "vary", 7), "edges", flush=True)


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name, flush=True)
