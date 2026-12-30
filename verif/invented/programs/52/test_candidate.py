"""Own test of candidate.py: a requester and a judge written from the sheet alone.

    python3 test_candidate.py [--repo DIR] [--mode vary|min|max] [--seed N] [--phase NS]
                              [--set usual|damage|long|receipt|load|all] [--count N] [--jobs N] [--quick]

Nothing here is imported from candidate.py. `play` comes from verif/invented/play.py of the
repository (--repo, or the environment variable MIMIC, or a directory `mimic` nearby).
Set INVENTED_VERILOG=1 to run the chip's Verilog as well. Without arguments it runs a list of runs.
"""
import argparse
import os
from multiprocessing import Pool
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
WIRES = "ABCD"
IDLE = 22000
LEADER, CLOSE = (1, 2, 4), (5, 10, 9)
LEAD, SHUT = (3600, 3719), (4200, 4290)


# ---- the sheet ------------------------------------------------------------------------------------
def byte_runs(b, j, p, d):
    r = (p // 32 + 3 * j + 2 * d) % 4
    h, u = 257, 1 + ((b + 37 * r) & 255)
    i, w = 0, []
    while u:
        q, v = divmod(h, u)
        z = (q - 1) // 36
        w += [(13 + j2 % 2, 2) for j2 in range(z)]
        w.append((1 + 6 * (i % 2) + (q - 1) % 6, 1 + (q - 1) // 6 % 6))
        h, u, i = u, v, i + 1
    return w


def pack(x, d, wrong=0):
    c = 77 + 21 * d
    for j, a in enumerate(x):
        c = (c * 23 + (j + 1) * (a ^ c) + (a >> 4)) % 251
    return x[1::2] + [(c + wrong) % 256] + x[::2]


def turned(w, j, x, sign):
    h = x[j % len(x)] + x[(j + 1) % len(x)]
    return [(1 + (m - 1 + sign * h) % 14, k) for m, k in w]


def coded_runs(coded, d, x=None):
    """One list of runs for each coded byte, without delimiters."""
    out, p = [], 0
    for j, b in enumerate(coded):
        w = byte_runs(b, j, p, d)
        out.append(turned(w, j, x, 1) if d == 1 else w)
        p = b
    return out


class State:
    def __init__(self):
        self.s = [3, 2, 7, 19]

    def request(self, x):
        s, y = self.s, []
        for a in x:
            i = (a + s[2]) % 4
            u = s[i]
            y.append((a + u - s[0]) & 255)
            s[i] = (u + a + s[i - 1] + 1) % 253
        return y, [(x[0] ^ ((y[-1] + len(y)) & 255)) % 256]

    def receipt(self, z):
        k = z[0] % 4
        self.s = self.s[k:] + self.s[:k]
        self.s[0] ^= z[0]


def inside(t, k, u):
    return k * u <= t <= k * u + 55


def read(spans, d, x=None):
    """The payload of a complete frame [(mask, ns), ...], or None. Judges every limit of the sheet."""
    if len(spans) < 4 or spans[0][0] != LEADER[d] or not LEAD[0] <= spans[0][1] <= LEAD[1]:
        return None
    u = spans[0][1] // 12
    if spans[-1][0] != CLOSE[d] or not SHUT[0] <= spans[-1][1] <= SHUT[1]:
        return None
    if spans[1][0] != 0 or not inside(spans[1][1], 2, u):
        return None
    records, w = [], []
    for m, t in spans[2:-1]:
        if m == 0:
            return None
        if m != 15:
            w.append((m, t))
            continue
        k = next((k for k in (7, 8, 9) if inside(t, k, u)), None)
        if k is None or not w or (k > 7 and d) or len(records) < k - 7:
            return None
        if k == 8:
            records.pop()
        if k == 9:
            records[-2:] = [w, records[-2]]
        else:
            records.append(w)
        w = []
    if w or not 2 <= len(records) <= 33:
        return None
    coded, p = [], 0
    for j, w in enumerate(records):
        ks = [(m, next((k for k in range(1, 7) if inside(t, k, u)), None)) for m, t in w]
        if any(k is None for _, k in ks):
            return None
        if d == 1:
            ks = turned(ks, j, x, -1)
        found = [b for b in range(256) if byte_runs(b, j, p, d) == ks]
        if len(found) != 1:
            return None
        p = found[0]
        coded.append(p)
    n = len(coded) - 1
    data = [0] * n
    data[1::2], data[::2] = coded[:n // 2], coded[n // 2 + 1:]
    return data if pack(data, d) == coded else None


# ---- what is sent -----------------------------------------------------------------------------------
class Timer:
    def __init__(self, seed, mode):
        self.r, self.mode = random.Random(seed), mode

    def pick(self, lo, hi):
        return lo if self.mode == "min" else hi if self.mode == "max" else self.r.randint(lo, hi)


def apart(ks, first, last):
    """Widths at least 100 ns from k units of any legal frame (U = 300 to 309) and from the close."""
    legal = [(k * 300, k * 309 + 55) for k in ks] + [SHUT]
    return [t for t in range(first, last) if all(t <= lo - 100 or t >= hi + 100 for lo, hi in legal)]


def illegal(r, near):
    """A wrong width for a run. Never less than 250 ns: no wire may change sooner."""
    fits = apart(range(1, 10), 250, 5200)
    if near:                                                    # just outside a legal width
        edge = {t for t in fits if t - 1 not in fits or t + 1 not in fits}
        return r.choice(sorted(edge))
    return r.choice(fits)


def frame(x, d, timer, r, kind="ok"):
    """[(mask, ns), ...] of one frame."""
    lead = timer.pick(*LEAD)
    if kind == "unknown":
        lead = r.choice([3819, 3900, 4400, 3500, 3300, 2500, 1200])
    u = lead // 12
    if kind == "unknown" and (u < 250 or r.random() < .5):
        u = 304
    wide = lambda k: timer.pick(k * u, k * u + 55)
    records = coded_runs(pack(x, d, int(kind == "check")), d)
    body = [[(m, wide(k)) for m, k in w] + [(15, wide(7))] for w in records]
    last = len(records) - 1

    def noise(bad):
        w = [(m, wide(k)) for m, k in byte_runs(r.randrange(256), r.randrange(4), r.randrange(256), d)]
        if bad == "runs":
            i = r.randrange(len(w))
            w[i] = (w[i][0], illegal(r, r.random() < .5))
        if bad == "masks":
            m = 0
            w = []
            for _ in range(r.randint(1, 9)):
                m = r.choice([v for v in range(1, 15) if v != m])
                w.append((m, wide(r.randint(1, 6))))
        return w

    j = r.randrange(len(records))
    if kind == "repair8":                                       # a damaged record, then again
        for _ in range(r.randint(1, 3)):
            w = body[j]
            body[j] = noise(r.choice(["runs", "masks", None])) + [(15, wide(7))]
            again = w[:-1] + [(15, wide(8))]
            more = [noise(r.choice(["runs", "masks"])) + [(15, wide(8))]] if r.random() < .3 else []
            body[j + 1:j + 1] = more + [again]
            break
    if kind == "repair9" and last >= 1:                         # P is where W belongs, Q is anything
        j = r.randrange(last)
        body[j:j + 2] = [body[j + 1][:-1] + [(15, wide(7))], noise(r.choice(["runs", "masks", None])) + [(15, wide(7))],
                         body[j][:-1] + [(15, wide(9))]]
    if kind == "timing":
        w = r.randrange(len(body))
        i = r.randrange(len(body[w]) - 1)
        body[w][i] = (body[w][i][0], illegal(r, r.random() < .5))
    if kind == "delimiter":
        w = r.randrange(len(body))
        fits = apart((7, 8, 9), 300, 4500)
        near = [t for t in fits if t - 1 not in fits or t + 1 not in fits]
        body[w][-1] = (15, r.choice([r.choice(fits), r.choice(near)]))
    if kind == "target8":
        body[0][-1] = (15, wide(8))
    if kind == "target9":
        body[r.randrange(min(2, len(body)))][-1] = (15, wide(9))
    if kind == "mask":
        w = r.randrange(len(body))
        i = r.randrange(len(body[w]) - 1)
        near = {body[w][i][0], body[w][i + 1][0], body[w][i - 1][0] if i else 0}
        body[w][i] = (r.choice([m for m in range(1, 15) if m not in near]), body[w][i][1])
    if kind == "missing":                                       # a record too few
        del body[j]
    if kind == "extra":
        body.insert(j, list(body[j]))
    if kind == "bare":                                          # a run too few in a record
        w = r.choice([w for w in body if len(w) > 2])
        del w[r.randrange(len(w) - 1)]
        for i in range(len(w) - 1, 0, -1):
            if w[i][0] == w[i - 1][0]:
                del w[i]
    gap, close, shut = wide(2), CLOSE[d], timer.pick(*SHUT)
    if kind == "gap":
        gap = r.choice([2 * u - 100, 2 * u + 155, 300, 1000, 1500])
    if kind == "close":
        shut = r.choice([4100, 4390, 4000, 4500, 3000, 5000])
    if kind == "other close":
        close = r.choice([m for m in range(1, 15) if m != close])
    if kind == "empty":
        body = [[(15, wide(7))]] + body
    if kind == "nothing":
        body = []
    if kind == "idle":                                          # released in the middle, then on
        w = r.randrange(len(body))
        i = r.randrange(len(body[w]))
        body[w].insert(i, (0, r.choice([300, 620, 1500, 5000, 15000])))
        if w == 0 and i == 0:
            body[0].insert(0, (3, 400))
        out = [run for w in body for run in w]
        out = [run for i, run in enumerate(out) if i == 0 or run[0] != out[i - 1][0]]
        body = [out]
    spans = [(LEADER[d], lead), (0, gap)] + [run for w in body for run in w] + [(close, shut)]
    if kind == "short":
        cut = r.randrange(1, len(spans) - 1)
        spans = spans[:cut]
        while not spans[-1][0]:
            spans.pop()
    if kind == "paused leader":
        spans[:1] = [(LEADER[d], 1200), (0, 1200), (LEADER[d], spans[0][1] - 2400)]
    if kind == "wrong leader":
        spans[0] = (r.choice([2, 4, 8, 3, 5, 15]), spans[0][1])
    return spans


DAMAGE = ("check unknown short timing delimiter target8 target9 mask missing extra bare gap close "
          "nothing empty idle").split() + ["other close", "wrong leader", "paused leader"]
RECEIPTS = ["none", "value", "check", "timing", "late", "early", "short", "close", "gap", "unknown", "repair8"]


def cases(seed, which, count):
    """(kind of request, payload, kind of receipt)"""
    r = random.Random(seed)
    out = []
    for i in range(count):
        n = {0: 1, 1: 2, 3: 32}.get(i, r.choice([1, 1, 2, 3, 4, 5, 7, r.randint(1, 32)]))
        kind, back = "ok", "ok"
        if which == "usual":
            if i > 3:
                kind = r.choice(["ok"] * 5 + ["repair8", "repair8", "repair9", "check", "unknown", "short", "timing"])
        elif which == "damage":
            kind = DAMAGE[(i // 2 + seed) % len(DAMAGE)] if i % 2 else r.choice(["ok", "repair8", "repair9"])
            n = min(n, 6)
        elif which == "long":
            n, kind = r.choice([31, 32]), r.choice(["ok", "repair8", "repair9"])
        elif which == "receipt":
            back = RECEIPTS[(i // 2 + seed) % len(RECEIPTS)] if i % 2 else "ok"
            n = min(n, 5)
        x = [r.randrange(256) for _ in range(n)]
        if which == "load":
            x = ("request", "answer")[i % 2]
        if which == "long" and i % 3 == 1:
            x = [r.choice([0, 255, 3, 128]) for _ in range(n)]
        out.append((kind, [0x53] if i == 0 and which != "load" else x, back))
    return out


def hardest(r, state, want):
    """32 bytes with records as short as can be (want "request"), or whose answer has as many runs
    as can be (want "answer"). The check byte is what it is."""
    x, s, y = [], list(state), []
    for t in range(32):
        j = t // 2 if t % 2 else 17 + t // 2
        best = []
        for a in range(256):
            i = (a + s[2]) % 4
            b = a if want == "request" else (a + s[i] - s[0]) & 255
            p = 0 if t < 2 else (x if want == "request" else y)[t - 2]
            w = byte_runs(b, j, p, int(want == "answer"))
            best.append((sum(k for _, k in w) if want == "request" else sum(k for _, k in w) / len(w) ** 2, r.random(), a))
        a = min(best)[2]
        i = (a + s[2]) % 4
        u = s[i]
        x.append(a)
        y.append((a + u - s[0]) & 255)
        s[i] = (u + a + s[i - 1] + 1) % 253
    return x


class Requester:
    """step() as INTERFACE.txt has it. Sends the cases one after the other, judges each answer
    as it comes and gives a receipt."""

    def __init__(self, todo, seed, mode, worked=False):
        self.todo, self.timer, self.r = todo, Timer(seed ^ 77, mode), random.Random(seed ^ 991)
        self.state, self.index = State(), -1
        self.level = self.drive = 0
        self.script = []                # (ns, mask) still to send
        self.next = IDLE if worked else IDLE + (0 if mode == "min" else 137)
        self.last = 0
        self.phase = "rest"             # rest, request, answer, receipt
        self.spans, self.results = [], []

    def plan(self, at, spans):
        for mask, ns in spans:
            self.script.append((at, mask))
            at += ns
        self.script.append((at, 0))
        return at

    def step(self, now, changes, wake):
        out = {}
        if wake and self.phase in ("rest", "answer") and not self.script and self.next == now:
            self.begin(now)
        if wake and self.script and self.script[0][0] == now:
            _, mask = self.script.pop(0)
            out = {w: 0 if mask >> i & 1 else None for i, w in enumerate(WIRES) if (mask ^ self.drive) >> i & 1}
            self.drive = mask
        if changes:
            old = self.level
            for w, v in changes.items():
                bit = 1 << WIRES.index(w)
                self.level = self.level & ~bit if v else self.level | bit
            if self.phase == "answer" and not self.script:
                self.listen(now, old)
            elif self.phase in ("request", "receipt") and not self.script:
                self.sent(now)
            self.last = now
            if self.phase != "request" and self.phase != "receipt" and self.next is not None or self.phase == "rest":
                self.next = self.after(now)
        return out, self.alarm(now)

    def after(self, now):
        if self.level or self.index + 1 >= len(self.todo):
            return None
        return now + IDLE + self.timer.r.choice([0, 0, 40, 5000, 90000]) * (self.timer.mode == "vary")

    def alarm(self, now):
        if self.script:
            return self.script[0][0]
        return self.next if self.next is not None and self.next > now else None

    def begin(self, now):
        self.index += 1
        self.kind, self.x, self.back = self.todo[self.index]
        if self.x in ("request", "answer"):
            self.x = hardest(self.r, self.state.s, self.x)
        spans = frame(self.x, 0, self.timer, self.r, self.kind)
        self.valid = read(spans, 0)
        self.spans_sent = spans
        self.y = None
        self.plan(now, spans)
        self.phase = "request"

    def sent(self, now):
        if self.phase == "request":
            if self.valid is not None:
                self.y, self.z = self.state.request(self.valid)
            self.results.append([self.kind, self.valid, self.y, self.back, "no answer", now])
            self.ended, self.phase, self.spans, self.heard = now, "answer", [], None
        else:
            self.phase = "rest"
        self.next = self.after(now)

    def listen(self, now, old):
        if self.heard is None:
            self.heard = now
            return
        self.spans.append((old, now - self.last))
        if self.level or self.spans[-1][0] != CLOSE[1] or self.spans[-1][1] < SHUT[0]:
            return
        result = self.results[-1]
        x = self.valid
        if x is None:
            result[4] = "an answer to nothing"
            return
        delay, t = self.heard - self.ended, 140 * (len(x) % 4)
        y = read(self.spans, 1, x)
        if not 1050 + t <= delay <= 12000 + t:
            result[4] = "answer after %d ns" % delay
        elif y != self.y:
            result[4] = "wrong answer"
        else:
            result[4] = "right"
            result.append(delay)
        self.phase = "rest"
        if self.back == "none" or result[4] != "right":
            return
        z, kind = list(self.z), "ok" if self.back in ("ok", "late", "early", "value") else self.back
        if self.back == "value":
            z[0] ^= 1 << self.r.randrange(8)
        wait = {"late": 12500, "early": 700}.get(self.back) or self.timer.pick(800, 12400)
        spans = frame(z, 2, self.timer, self.r, kind)
        if self.back not in ("late", "early", "value") and read(spans, 2) == z:
            self.state.receipt(z)
        self.plan(now + wait, spans)
        self.phase, self.next = "receipt", None


def judge(trace, end, requester):
    """What an instrument sees: no edge too soon, and the answers where they belong."""
    faults, recent = [], {}
    for t, changes in trace:
        for w in changes:
            if t - recent.get(w, -250) < 250:
                faults.append("two edges of %s within 250 ns at %d" % (w, t))
            recent[w] = t
    if len(requester.results) != len(requester.todo):
        faults.append("only %d requests were sent" % len(requester.results))
    for i, result in enumerate(requester.results):
        kind, x, y, back, said = result[:5]
        if (said != "right") if x is not None else (said != "no answer"):
            faults.append("request %d (%s, %s bytes, receipt %s): %s" % (i + 1, kind, x and len(x), back, said))
    return faults


# ---- the runs ------------------------------------------------------------------------------------------
def worked_example():
    """The capture that the sheet prints, for the requester and the judge themselves."""
    text = """22000/A 25600/- 26200/AB 26500/BD 27400/A 27700/BD 28000/ABCD 30100/ABC 30580/CD
    32080/ABCD 34180/AC 34480/ABC 35080/A 35680/ABCD 38380/AC 42580/-
    43770/B 47370/- 47970/BCD 48270/ABD 48870/CD 49470/ABD 50070/BC 51270/ABCD
    53370/ACD 53670/AC 53970/ACD 54270/BC 54570/BCD 54870/AC 55170/ACD 55470/AD
    55770/ABCD 57870/BD 62070/- 62870/C 66470/- 67070/B 67370/ABC 67670/A 67970/ABD 68270/AB 68870/ABCD 70970/B
    71270/ABC 71570/ACD 72170/BCD 72770/A 73670/ABCD 75770/AD 79970/-"""
    points = [(int(t), sum(1 << WIRES.index(w) for w in m if w != "-")) for t, m in (p.split("/") for p in text.split())]
    spans = [(m, u - t) for (t, m), (u, _) in zip(points, points[1:])]
    cuts = [i for i, (m, t) in enumerate(spans) if m == 0 and t in (1190, 800)]
    state = State()
    x = read(spans[:cuts[0]], 0)
    y, z = state.request(x)
    assert x == [0x53] and state.s == [3, 2, 93, 19]
    assert read(spans[cuts[0] + 1:cuts[1]], 1, x) == y == [0x57]
    assert read(spans[cuts[1] + 1:], 2) == z == [0x0B]
    state.receipt(z)
    assert state.s == [24, 3, 2, 93]


def play_module(repo):
    places = [repo, os.environ.get("MIMIC"), HERE / "mimic", HERE.parent / "mimic", HERE.parent / "work" / "mimic", Path.cwd()]
    for place in places:
        if place and (Path(place) / "verif/invented/play.py").is_file():
            sys.path.insert(0, str(Path(place).resolve() / "verif/invented"))
            import play
            return play
    raise SystemExit("where is the repository? --repo DIR")


def one(task):
    repo, which, mode, seed, phase, count = task
    play = play_module(repo)
    requester = Requester(cases(seed, which, count), seed, mode)
    try:
        trace, end = play.play(requester, HERE / "candidate.py", WIRES, phase)
        faults = judge(trace, end, requester)
    except Exception as error:
        faults = ["%s: %s" % (type(error).__name__, error)]
    delays = [r[6] for r in requester.results if len(r) > 6]
    return task, faults, len(delays), (min(delays), max(delays)) if delays else None


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--repo")
    p.add_argument("--mode", choices=("vary", "min", "max"))
    p.add_argument("--set", choices=("usual", "damage", "long", "receipt", "load", "all"), default="all")
    p.add_argument("--seed", type=int)
    p.add_argument("--phase", type=int)
    p.add_argument("--count", type=int, default=40)
    p.add_argument("--jobs", type=int, default=os.cpu_count())
    p.add_argument("--quick", action="store_true")
    a = p.parse_args()
    worked_example()
    print("the worked exchange of the sheet reads as printed", flush=True)
    seeds = [a.seed] if a.seed is not None else [1] if a.quick else range(1, 5)
    tasks = []
    for seed in seeds:
        for i, which in enumerate(("usual", "damage", "long", "receipt", "load")):
            for j, mode in enumerate(("vary", "min", "max")):
                if a.set in ("all", which) and a.mode in (None, mode):
                    phase = (0, 7, 14, 20)[(seed + i + j) % 4] if a.phase is None else a.phase
                    tasks.append((a.repo, which, mode, seed, phase, min(a.count, 12) if which in ("long", "load") else a.count))
    bad = 0
    with Pool(a.jobs) as pool:
        for task, faults, answers, delays in pool.imap(one, tasks):
            bad += bool(faults)
            print("FAIL" if faults else "PASS", *task[1:], "%d right answers" % answers, "delay %d to %d ns" % delays if delays else "",
                  flush=True)
            for fault in faults[:5]:
                print("     ", fault)
    print("%d of %d runs right" % (len(tasks) - bad, len(tasks)))
    return int(bad > 0)


if __name__ == "__main__":
    sys.exit(main())
