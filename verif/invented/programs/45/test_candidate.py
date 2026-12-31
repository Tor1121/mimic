"""Test of candidate.py: a requester for Elm Lantern, written from the sheet alone.

    MIMIC=<repository> python3 -m pytest -q test_candidate.py          the tests below
    MIMIC=<repository> python3 test_candidate.py SEED [vary|min|max] [PHASE] [mixed|damage|receipt|long|storm|idle]
    INVENTED_VERILOG=1 ...                                              the Verilog as well

Without MIMIC the repository is looked for in ./mimic and ../mimic. The requester shares no code
with candidate.py. It judges every answer to the nanosecond and sends the receipt only for a right one.
"""
import os
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
ROOT = next((p for p in (Path(os.environ.get("MIMIC", HERE / "mimic")), HERE.parent / "mimic")
             if (p / "verif/invented/play.py").is_file()), None)
if ROOT is None:
    raise SystemExit("set MIMIC to the unpacked repository")
sys.path.insert(0, str(ROOT / "verif/invented"))
from play import play  # noqa: E402

CANDIDATE = HERE / "candidate.py"
QUIET = 22000
LEADER, CLOSE = (1, 2, 4), (5, 10, 9)


# ------------------------------------------------------------------ the sheet
def check_byte(x, d):
    c = 33 + 39 * d
    for a in x:
        c = (((c & 15) << 4 | c >> 4) + a * 11 + (c ^ a) // 4) & 255
    return c


def pack(x, d):
    return x[::-1] + [check_byte(x, d)]


def byte_runs(b, j, p, d, x=None):
    r = (j ^ d ^ (p >> 5)) & 3
    u = b ^ (r * 51)
    t = [((u >> i) & 1) + 2 * ((u >> (i + 4)) & 1) for i in range(4)]
    w = [(1 + 4 * (i % 2) + t[i], i + 1) for i in range(4)]
    w.append((14, 1 + sum(t) % 6))
    if d == 1:
        h = sum(x[:1 + j % len(x)])
        w = [(1 + (m - 1 + h) % 14, k) for m, k in w]
    return w


def records(coded, d, x=None):
    """The records of a frame as lists of runs."""
    return [byte_runs(b, j, coded[j - 1] if j else 0, d, x) for j, b in enumerate(coded)]


def operate(x, s):
    y = []
    for a in x:
        i = (a >> 4) & 3
        y.append((a + s[i] - s[i - 1]) & 255)
        s[i] = (s[i] * 3 + 2 * a + 1) // 5
    return y, [(x[0] + 7 * y[-1] + len(x)) % 256]


def receive_receipt(s, z):
    k = z[0] % len(s)
    s = s[k:] + s[:k]
    s[0] ^= z[0]
    return s


def decode_strict(spans, d, x):
    """The payload of an answer, or a reason. Every limit is exact."""
    if not spans or spans[0][0] != LEADER[d] or not 3600 <= spans[0][1] <= 3719:
        return "leader"
    if spans[-1][0] != CLOSE[d] or not 4200 <= spans[-1][1] <= 4290:
        return "close"
    u, body = spans[0][1] // 12, spans[1:-1]

    def fits(span, mask, k):
        return span[0] == mask and k * u <= span[1] <= k * u + 55
    if not body or not fits(body[0], 0, 2):
        return "gap"
    body, coded = body[1:], []
    if len(body) % 6 or not 2 <= len(body) // 6 <= 33:
        return "records"
    for j in range(len(body) // 6):
        got = body[6 * j:6 * j + 6]
        if not fits(got[5], 15, 7):
            return "delimiter"
        found = [b for b in range(256)
                 if all(fits(g, *w) for g, w in zip(got, byte_runs(b, j, coded[-1] if coded else 0, d, x)))]
        if len(found) != 1:
            return "record %d" % j
        coded += found
    payload = coded[-2::-1]
    return payload if pack(payload, d) == coded else "check"


# ------------------------------------------------------------------ frames, good and bad
class Frames:
    def __init__(self, seed, mode):
        self.r = random.Random(seed)
        self.mode = mode

    def pick(self, lo, hi):
        return lo if self.mode == "min" else hi if self.mode == "max" else self.r.choice(
            (lo, hi, self.r.randint(lo, hi), self.r.randint(lo, hi)))

    def lay(self, recs, d, ks=None):
        """Leader, gap, records, close as [mask, ns]. U is spans.u."""
        lead = self.pick(3600, 3719)
        u = lead // 12
        run = lambda m, k: [m, self.pick(k * u, k * u + 55)]                # noqa: E731
        out = [[LEADER[d], lead], run(0, 2)]
        for n, rec in enumerate(recs):
            out += [run(m, k) if type(k) is int else [m, int(k[0])] for m, k in rec]
            out.append(run(15, ks[n] if ks else 7))
        return out + [[CLOSE[d], self.pick(4200, 4290)]], u

    def junk(self, u=None):
        """A damaged record: any runs on masks 1 to 14."""
        r = self.r
        n = r.choice((1, 1, 2, 3, 4, 5, 5, 6, 9, 12))
        out, last = [], 15
        for _ in range(n):
            m = r.choice([m for m in range(1, 15) if m != last])
            last = m
            out.append((m, (r.choice((300, 480, 700, 1000, 1291, 2500, r.randint(300, 5000))),)))
        return out

    def broken(self, rec):
        """A record with one thing wrong."""
        r, rec = self.r, [list(x) for x in rec]
        i = r.randrange(5)
        what = r.choice(("short", "long", "mask", "drop", "width"))
        if what == "short":
            rec[i][1] = (rec[i][1] * 300 - 100,)
        elif what == "long":
            rec[i][1] = (rec[i][1] * 309 + 155,)
        elif what == "mask":
            rec[i][0] = r.choice([m for m in range(9, 14)])
        elif what == "drop":
            del rec[i:]
            rec = rec or [[3, 1]]
        else:
            rec[4][1] = rec[4][1] % 6 + 1
        return [tuple(x) for x in rec]

    def storm(self, x):
        """Many damaged records, as short as they can be, each replaced by the next."""
        r, target = self.r, records(pack(x, 0), 0)
        script, ks = [], []
        for rec in target:
            n = r.choice((1, 5, 12, 25))
            script += [[(r.randint(1, 14), (250 if self.mode == "min" else 300,))] for _ in range(n)] + [rec]
            ks += [7] + [8] * n
        return self.lay(script, 0, ks)[0]

    def repaired(self, x):
        """Valid after its edits."""
        r, target = self.r, records(pack(x, 0), 0)
        script, ks, have = [], [], 0           # have: how many final records stand
        while have < len(target) or not script:
            what = r.choice(("plain", "plain", "eight", "nine", "ninebad", "twice"))
            bad = lambda: self.junk() if r.random() < .5 else self.broken(r.choice(target))     # noqa: E731
            if what == "eight" or what == "twice":
                script.append(bad())
                ks.append(7)
                if what == "twice":
                    script.append(bad())
                    ks.append(8)
                script.append(target[have])
                ks.append(8)
                have += 1
            elif what == "nine" and have + 1 < len(target):
                # [.., P=second, Q=bad] becomes [.., first, second]
                script += [target[have + 1], bad(), target[have]]
                ks += [7, 7, 9]
                have += 2
            elif what == "ninebad" and have + 1 < len(target):
                # P is bad and stands in second place: replace it there
                script += [bad(), bad(), target[have], target[have + 1]]
                ks += [7, 7, 9, 8]
                have += 2
            else:
                script.append(target[have])
                ks.append(7)
                have += 1
        return self.lay(script, 0, ks)[0]

    DAMAGE = ("check unknown leadshort leadlong gapshort gaplong truncated closemask closeshort closelong runshort "
              "runlong delimshort delimlong delimwide width mask extrarun missingrun idle idledelim glitch eight nine "
              "empty none tail long toomany one split bad kept fivehundred receiptlead").split()

    def damaged(self, x, what):
        r = self.r
        coded = pack(x, 0)
        recs = records(coded, 0)
        n = len(recs)
        i = r.randrange(n)
        at = 2 + 6 * i                          # first run of record i in the spans
        if what == "check":
            coded[-1] ^= 1 << r.randrange(8)
            return self.lay(records(coded, 0), 0)[0]
        if what == "eight":
            return self.lay(recs, 0, [8] + [7] * (n - 1))[0]
        if what == "nine":
            return self.lay([recs[0]] + recs, 0, [7, 9] + [7] * (n - 1))[0]
        if what == "empty":
            return self.lay([], 0)[0]
        if what == "one":
            return self.lay(recs[:1], 0)[0]
        if what == "toomany":
            coded = pack([r.randrange(256) for _ in range(33)], 0)
            return self.lay(records(coded, 0), 0)[0]
        if what == "kept":
            return self.lay(recs[:i] + [self.junk()] + recs[i + 1:], 0)[0]
        if what == "bad":
            return self.lay(recs[:i] + [self.broken(recs[i])] + recs[i + 1:], 0)[0]
        s, u = self.lay(recs, 0)
        j = at + r.randrange(5)
        if what == "unknown":
            s[0][0] = r.choice((2, 3, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15))
        elif what == "receiptlead":
            s[0][0] = 4
        elif what == "leadshort":
            s[0][1] = r.choice((3500, 3400, 3000))
        elif what == "leadlong":
            s[0][1] = r.choice((3819, 3900, 4245))
        elif what == "gapshort":
            s[1][1] = 2 * u - r.choice((100, 200, 300))
        elif what == "gaplong":
            s[1][1] = 2 * u + 55 + r.choice((100, 200, 700, 1700, 6000))
        elif what == "truncated":
            s = s[:r.randint(1, len(s) - 1)]
        elif what == "closemask":
            s[-1][0] = r.choice([m for m in range(1, 15) if m != 5])
        elif what == "closeshort":
            s[-1][1] = r.choice((4100, 3700, 2000, 600))
        elif what == "closelong":
            s[-1][1] = r.choice((4390, 4500, 9000, 30000))
        elif what == "runshort":
            s[j][1] = s[j][1] // u * u - 100
        elif what == "runlong":
            s[j][1] = s[j][1] // u * u + 155
        elif what == "delimshort":
            s[at + 5][1] = 7 * u - r.choice((100, 300, 1000, 1500))
        elif what == "delimlong":
            s[at + 5][1] = r.choice((7 * u + 155, 8 * u - 100, 8 * u + 155, 9 * u - 100, 9 * u + 155, 11 * u))
        elif what == "delimwide":
            s[at + 5][1] = r.choice((6, 10, 11)) * u
        elif what == "width":
            k = s[at + 4][1] // u
            s[at + 4][1] = r.choice([q for q in range(1, 8) if q != k]) * u + 20
        elif what == "mask":
            s[j][0] = r.choice([m for m in range(9, 14)])
        elif what == "extrarun":
            s.insert(at + 5, [r.choice((3, 9, 13)), u + 20])
        elif what == "missingrun":
            del s[j]
        elif what == "idle":
            s[j][0] = 0
        elif what == "idledelim":
            s[at + 5][0] = 0
        elif what == "glitch":                  # another mask for a moment, and back
            q = at + 3
            m, ns = s[q]
            s[q:q + 1] = [[m, 400], [m ^ 1 or 8, 260], [m, ns - 660]]
        elif what == "none":
            s = s[:2]
        elif what == "tail":
            s[-1:-1] = [[3, u + 20]]
        elif what == "long":
            s[j][1] = r.choice((6000, 25000))
        elif what == "split":                   # an idle after a delimiter
            s.insert(at + 6, [0, r.choice((300, 2 * u, 7 * u, 5000))])
        elif what == "fivehundred":
            s = [[1, 1000], [0, 500]] + s
        else:
            raise ValueError(what)
        return s


RECEIPTS = ("missing late early check other lead run delim repair close idle two").split()


class Requester:
    """The rule of play.py. plan: (what, payload, what to do with the receipt)."""

    def __init__(self, plan, seed, mode="vary", idle=(QUIET, QUIET)):
        self.plan, self.frames, self.idle = plan, Frames(seed, mode), idle
        self.s = [0, 64, 128, 192]
        self.queue, self.bus, self.mine = [], 0, 0
        self.at = -1
        self.next = QUIET
        self.phase = "wait"
        self.delays, self.good = [], 0
        self.edge, self.apart = {}, 10 ** 6
        self.faults = []

    def fault(self, text):
        self.faults.append("request %d (%s): %s" % (self.at, self.plan[self.at][:1] + self.plan[self.at][2:], text))

    def schedule(self, t, spans):
        self.queue = []
        for m, ns in spans:
            self.queue.append((t, m))
            t += ns
        self.queue.append((t, 0))
        self.next = self.queue[0][0]

    def step(self, now, changes, wake):
        out = {}
        if wake and self.next == now:
            if not self.queue:
                self.begin(now)
            t, mask = self.queue.pop(0)
            for i, w in enumerate("ABCD"):
                if (mask ^ self.mine) >> i & 1:
                    out[w] = 0 if mask >> i & 1 else None
            self.mine = mask
            if self.queue:
                self.next = self.queue[0][0]
            else:
                self.next = None
                self.sent(now)
                if not out and self.bus == 0 and self.at + 1 < len(self.plan):      # it broke off in an idle
                    self.next = max(now + 1, self.last + self.frames.r.randint(*self.idle))
        if changes:
            old = self.bus
            for w, v in changes.items():
                bit = 1 << "ABCD".index(w)
                self.bus = self.bus & ~bit if v else self.bus | bit
            if not self.queue and now != self.finish:
                for w in changes:                       # edges of one pin in our answer: 250 ns apart
                    self.apart = min(self.apart, now - self.edge.get(w, -10 ** 6))
                    self.edge[w] = now
                self.heard(now, old)
            self.last = now
            if not self.queue and self.phase != "receipt":
                self.next = None if self.bus or self.at + 1 == len(self.plan) else now + self.frames.r.randint(*self.idle)
        return out, self.next

    finish = last = None

    def begin(self, now):
        if self.phase == "answer":
            self.fault("no answer")
        elif self.phase == "hear":
            self.fault("the answer did not end")
        self.at += 1
        what, x, _ = self.plan[self.at]
        f = self.frames
        self.x, self.expect = x, None
        if what == "ok":
            spans = f.lay(records(pack(x, 0), 0), 0)[0]
        elif what == "repair":
            spans = f.repaired(x)
        elif what == "storm":
            spans = f.storm(x)
        else:
            spans = f.damaged(x, what)
        if what in ("ok", "repair", "storm"):
            self.expect, self.z = operate(x, self.s)
        self.schedule(now, spans)
        self.phase = "send"

    def sent(self, now):
        self.finish = now
        if self.phase == "send":
            self.phase = "answer" if self.expect is not None else "silence"
        else:
            self.phase = "silence"
        self.heard_spans = []

    def heard(self, now, old):
        if self.phase in ("silence", "wait"):
            self.fault("not silent")
            self.phase = "wait"
        elif self.phase == "answer":
            delay, t = now - self.finish, 110 * (self.x[0] & 3)
            self.delays.append(delay)
            if not 1050 + t <= delay <= 13200 + t:
                self.fault("the answer began after %d" % delay)
            self.phase = "hear"
        elif self.phase == "hear":
            self.heard_spans.append((old, now - self.last))
            if self.bus == 0 and old == 10 and 4200 <= now - self.last <= 4290:
                got = decode_strict(self.heard_spans, 1, self.x)
                if got != self.expect:
                    self.fault("answer %s, not %s" % (got, self.expect))
                    self.phase = "silence"
                    return
                self.good += 1
                self.receipt(now)

    def receipt(self, now):
        f, how = self.frames, self.plan[self.at][2]
        self.phase = "silence"
        if how == "missing":
            return
        z, delay = list(self.z), f.pick(800, 12400)
        if how == "check":
            recs = records([z[0], check_byte(z, 2) ^ 4], 2)
        elif how == "other":
            recs = records(pack([z[0] ^ 1], 2), 2)
        elif how == "two":
            recs = records(pack(z + z, 2), 2)
        else:
            recs = records(pack(z, 2), 2)
        spans, u = f.lay(recs, 2, [7, 7, 8] if how == "repair" else None) if how != "repair" else \
            f.lay([recs[0], recs[0], recs[1]], 2, [7, 7, 8])
        if how == "late":
            delay = f.r.choice((12500, 15000, 21000))
        elif how == "early":
            delay = f.r.choice((700, 500))
        elif how == "lead":
            spans[0][0] = f.r.choice((1, 2, 5, 12))
        elif how == "run":
            spans[2 + f.r.randrange(5)][1] += 200
        elif how == "delim":
            spans[7][1] -= 200
        elif how == "close":
            spans[-1][0] = 5
        elif how == "idle":
            spans.insert(8, [0, 400])
        elif how == "good":
            self.s = receive_receipt(self.s, z)
        self.phase = "receipt"
        self.schedule(now + delay, spans)

    def result(self):
        if self.phase in ("answer", "hear"):
            self.fault("no whole answer")
        if self.at + 1 != len(self.plan):
            self.faults.append("only %d requests" % (self.at + 1))
        return self.faults


def run(plan, seed, mode="vary", phase=0, idle=(QUIET, QUIET), candidate=CANDIDATE):
    requester = Requester(plan, seed, mode, idle)
    trace, _ = play(requester, candidate, "ABCD", phase, limit=200_000_000)
    faults = requester.result()
    return faults, requester, trace


# ------------------------------------------------------------------ plans
def some(r, n):
    return [r.randrange(256) for _ in range(n)]


def plan_mixed(seed, n=40):
    """Like the kinds the practice tests use: 28 good ones, 12 bad ones, all lengths."""
    r = random.Random(seed)
    lengths = {0: 1, 1: 2, 3: 32, 5: 3, 6: 4, 9: 8, 12: 16, 28: 1, 35: 1, 39: 5}
    bad = set(r.sample([i for i in range(n) if i not in lengths and i not in (8, 16, 24, 32)], 12))
    out = []
    for i in range(n):
        x = some(r, lengths.get(i, r.randint(1, 7)))
        what = r.choice(Frames.DAMAGE) if i in bad else "repair" if i in (1, 8, 16, 24, 32, 39) else "ok"
        out.append((what, x, "good"))
    return out


def plan_damage(seed):
    """Every damage once, a good request after each."""
    r = random.Random(seed)
    out = []
    kinds = list(Frames.DAMAGE)
    r.shuffle(kinds)
    for what in kinds:
        out += [(what, some(r, r.choice((1, 2, 2, 3, 5))), "good"), (r.choice(("ok", "repair")), some(r, r.randint(1, 3)), "good")]
    return out


def plan_receipt(seed):
    r = random.Random(seed)
    out = []
    for how in RECEIPTS:
        out += [("ok", some(r, r.randint(1, 3)), how), ("ok", some(r, r.randint(1, 3)), "good")]
    return out


def plan_long(seed):
    """32 bytes, the fastest there are: every width as small as it can be."""
    r = random.Random(seed)
    best = min((some(r, 32) for _ in range(300)),
               key=lambda x: sum(w[4][1] for w in records(pack(x, 0), 0)))
    return [("ok", best, "good"), ("ok", some(r, 32), "good"), ("repair", some(r, 32), "good"), ("repair", some(r, 31), "good")]


def plan_storm(seed):
    r = random.Random(seed)
    return [(r.choice(("storm", "storm", "ok")), some(r, r.randint(1, 4)), "good") for _ in range(16)]


def plan_idle(seed):
    """Pauses of any length between the exchanges."""
    return plan_mixed(seed)[:30] + plan_receipt(seed)[:8]


IDLE = dict(idle=(QUIET, 90000))
PLANS = dict(storm=plan_storm, idle=plan_idle, mixed=plan_mixed, damage=plan_damage, receipt=plan_receipt, long=plan_long)


# ------------------------------------------------------------------ tests
class Example(Requester):
    """The worked exchange of the sheet, at its times."""
    REQUEST = """22000/A 25600/- 26200/A 26500/AC 27100/A 28000/AC 29200/BCD 29500/ABCD 31600/ABC
        32080/CD 33580/ABCD 35680/AB 35980/D 36580/AB 37480/BC 38680/BCD 39580/ABCD 42280/AC 46480/-"""
    RECEIPT = """70450/C 74050/- 74650/C 74950/D 75550/C 76450/ABC 77650/BCD 79450/ABCD 81550/B
        81850/ABC 82450/AB 83350/D 84550/BCD 85450/ABCD 87550/AD 91750/-"""

    @staticmethod
    def spans(text):
        items = [i.split("/") for i in text.split()]
        times = [int(t) for t, _ in items]
        masks = [sum(1 << "ABCD".index(c) for c in m if c != "-") for _, m in items]
        return [[m, b - a] for m, a, b in zip(masks, times, times[1:])]


def test_the_sheets_example_fits_this_file():
    assert pack([0x7A], 0) == [0x7A, 0x66] and pack([0xBA], 1) == [0xBA, 0xBE] and pack([0x91], 2) == [0x91, 0x70]
    s = [0, 64, 128, 192]
    assert operate([0x7A], s) == ([0xBA], [0x91]) and s == [0, 64, 128, 164]
    assert receive_receipt(s, [0x91]) == [209, 128, 164, 0]
    answer = """47750/B 51350/- 51950/CD 52250/A 52850/ABD 53750/C 54950/BD 56450/ABCD 58550/CD 58850/A 59450/CD
        60350/C 61550/BD 63350/ABCD 65450/BD 69650/-"""
    assert decode_strict(Example.spans(answer), 1, [0x7A]) == [0xBA]
    assert decode_strict(Example.spans(Example.RECEIPT), 2, None) == [0x91]


def test_the_sheets_example():
    class Fixed(Frames):
        def damaged(self, x, what):
            return Example.spans(Example.REQUEST)

        def lay(self, recs, d, ks=None):
            return (Example.spans(Example.RECEIPT), 300) if d == 2 else super().lay(recs, d, ks)
    requester = Requester([("repair", [0x7A], "good"), ("ok", [1, 2, 3], "good")], 1)
    requester.frames = Fixed(1, "vary")
    requester.frames.repaired = lambda x: Example.spans(Example.REQUEST)
    play(requester, CANDIDATE, "ABCD", 0)
    assert requester.result() == [] and requester.s != [0, 64, 128, 192]


def good(name, seed, mode, phase):
    faults, requester, trace = run(PLANS[name](seed), seed, mode, phase, IDLE.get(name, (QUIET, QUIET)))
    assert faults == [] and requester.apart >= 250


def test_mixed():
    good("mixed", 1, "vary", 7)


def test_shortest():
    good("mixed", 2, "min", 14)


def test_longest():
    good("mixed", 3, "max", 20)


def test_every_damage():
    good("damage", 4, "vary", 0)


def test_every_receipt():
    good("receipt", 5, "vary", 7)


def test_storm_of_repairs():
    good("storm", 7, "min", 3)


def test_any_pause():
    good("idle", 8, "vary", 20)


def test_long_and_fast():
    good("long", 6, "min", 14)


if __name__ == "__main__":
    seed = int(sys.argv[1])
    mode = sys.argv[2] if len(sys.argv) > 2 else "vary"
    phase = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    name = sys.argv[4] if len(sys.argv) > 4 else "mixed"
    faults, requester, trace = run(PLANS[name](seed), seed, mode, phase, IDLE.get(name, (QUIET, QUIET)))
    print("FAIL" if faults else "PASS", name, seed, mode, phase, "%d answers, delay %d to %d ns, edges of a pin %d ns apart" % (
        requester.good, min(requester.delays or [0]), max(requester.delays or [0]), requester.apart))
    for f in faults:
        print("   ", f)
    sys.exit(bool(faults))
