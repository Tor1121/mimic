"""Test of candidate.py (Driftwood) with a requester written from the sheet alone.

    MIMIC=/path/to/mimic python3 test_candidate.py [all | example | runs | damage | lengths | sweep] [--phases 0,7,14,20]
    MIMIC=/path/to/mimic python3 -m pytest -q test_candidate.py

MIMIC is the unpacked repository (default: ./mimic, or this file inside it).
INVENTED_VERILOG=1 also runs the chip's Verilog, after `make -C verif/replay`.
"""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
for root in (os.environ.get("MIMIC"), HERE / "mimic", *HERE.parents):
    if root and (Path(root) / "verif/invented/play.py").is_file():
        sys.path.insert(0, str(Path(root).resolve() / "verif/invented"))
        break
from play import play  # noqa: E402

CANDIDATE = Path(os.environ.get("CANDIDATE", HERE / "candidate.py"))
IDLE = 50_000
PHASES = (0, 7, 14, 20)


# ------------------------------------------------------------------ the sheet
def check_byte(x):
    return sum((a + 1) * (j + 2) for j, a in enumerate(x)) % 256


def operation(x):
    return [a ^ (x[len(x) - 1 - j] >> 1) ^ j for j, a in enumerate(x)]


def groups(byte):
    return [byte >> 6 & 3, byte >> 4 & 3, byte >> 2 & 3, byte & 3]


def frame(coded, answer=False):
    """[(mask, k)] with the mask in the weights of its own direction."""
    runs = [(1, 9 if answer else 8), (0, 1)]
    for byte in coded:
        for v in groups(byte):
            runs += [(1 + v % 2, 1), (3, 1), (1 + v // 2, 2), (0, 1)]
    return runs + [(2, 12)]


def request(x, pick, c=None):
    return [(m, pick(k * 1100, k * 1100 + 300)) for m, k in frame([check_byte(x) if c is None else c, *x])]


def decode(runs, answer):
    """The payload of [(mask, ns)], or a reason (str)."""
    want = [(1, 9 if answer else 8), (0, 1)]
    if len(runs) < 3 or (len(runs) - 3) % 16:
        return "%d runs" % len(runs)
    coded = []
    for i in range(2, len(runs) - 1, 16):
        b = 0
        for g in range(i, i + 16, 4):
            entry, _, leave, _ = (m for m, _ in runs[g:g + 4])
            if entry not in (1, 2) or leave not in (1, 2):
                return "lane at run %d" % g
            v = entry - 1 + 2 * (leave - 1)
            b = b << 2 | v
        coded.append(b)
    want = frame(coded, answer)
    for i, ((m, ns), (wm, k)) in enumerate(zip(runs, want)):
        if m != wm or not k * 1100 <= ns <= k * 1100 + 300:
            return "run %d of %d: mask %d for %d ns" % (i, len(runs), m, ns)
    x = coded[1:]
    if not 1 <= len(x) <= 32 or check_byte(x) != coded[0]:
        return "length or check"
    return x


# -------------------------------------------------------------- the requester
class Requester:
    """Sends cases: (name, runs, answer or None, idle before it)."""

    def __init__(self, cases):
        self.cases, self.sent, self.queue = cases, [], []
        self.low = 0                            # wires that are low, A = 1, B = 2
        self.own = 0
        self.next = cases[0][3]

    def step(self, now, changes, wake):
        drive = {}
        for wire, level in changes.items():
            bit = "AB".index(wire) + 1
            self.low = self.low & ~bit if level else self.low | bit
        if wake and self.next == now:
            if not self.queue:
                t, self.queue = now, []
                for mask, ns in self.cases[len(self.sent)][1]:
                    self.queue.append((t, mask))
                    t += ns
                self.queue.append((t, 0))
                self.sent.append((now, t))
            _, mask = self.queue.pop(0)
            drive = {w: 0 if mask >> i & 1 else None for i, w in enumerate("AB") if (mask ^ self.own) >> i & 1}
            self.own = mask
            self.next = self.queue[0][0] if self.queue else None
        if changes and not self.queue and self.sent:
            more = len(self.sent) < len(self.cases)
            self.next = now + self.cases[len(self.sent)][3] if more and not self.low else None
        return drive, self.next


def spans(edges, end=None):
    """[(ns, {wire: level})] to [(mask, start, ns)], A = 1, B = 2."""
    low, out = 0, []
    for i, (t, changes) in enumerate(edges):
        for w, v in changes.items():
            low = low & ~(1 << "AB".index(w)) if v else low | 1 << "AB".index(w)
        until = edges[i + 1][0] if i + 1 < len(edges) else end
        out.append((low, t, None if until is None else until - t))
    return out


def talk(cases, phase=0, candidate=CANDIDATE):
    """Plays the cases. Returns the list of what is wrong, and the answers' start delays."""
    r = Requester(cases)
    trace, end = play(r, candidate, "AB", phase, limit=200_000_000)
    wrong, delays = [], []
    if len(r.sent) != len(cases):
        wrong.append("only %d of %d were sent" % (len(r.sent), len(cases)))
    for i, (name, runs, y, _) in enumerate(cases[:len(r.sent)]):
        start, stop = r.sent[i]
        until = r.sent[i + 1][0] if i + 1 < len(r.sent) else end
        mine = [(m, n) for m, _, n in spans([e for e in trace if start <= e[0] <= stop])[:-1]]
        joined = []
        for m, n in runs:                       # what was meant, equal neighbours joined
            if joined and joined[-1][0] == m:
                joined[-1] = (m, joined[-1][1] + n)
            else:
                joined.append((m, n))
        if mine != joined:
            wrong.append("%d %s: the device disturbed the request" % (i, name))
        tail = [e for e in trace if stop < e[0] < until]
        if y is None:
            if tail:
                wrong.append("%d %s: %d edges instead of silence" % (i, name, len(tail)))
            continue
        if not tail:
            wrong.append("%d %s: no answer" % (i, name))
            continue
        delay = tail[0][0] - stop
        delays.append(delay)
        if not 12_000 <= delay <= 30_000:
            wrong.append("%d %s: the answer starts after %d ns" % (i, name, delay))
        got = spans(tail)
        if got[-1][0]:
            wrong.append("%d %s: wires are not released" % (i, name))
        swap = (0, 2, 1, 3)                     # answer pins are BA
        x = decode([(swap[m], n) for m, _, n in got[:-1]], True)
        if x != y:
            wrong.append("%d %s: answer %s instead of %s" % (i, name, x, y))
    return wrong, delays


# ------------------------------------------------------------------ the cases
def timing(mode, rng):
    return {"min": min, "max": max, "vary": rng.randint}[mode]


def good(rng, pick, n=None, idle=IDLE, name="good"):
    x = [rng.randrange(256) for _ in range(n or rng.randint(1, 5))]
    return ("%s %d" % (name, len(x)), request(x, pick), operation(x), idle)


def forty(seed, mode):
    """Forty requests like those the brief describes: 28 good, 12 damaged."""
    rng = random.Random(seed)
    pick = timing(mode, rng)
    kinds = ["check", "leader", "short", "run"] * 3 + ["good"] * 27
    rng.shuffle(kinds)
    lengths = [1, 2, 3, 4, 8, 16, 32, 31, 32]
    cases = [good(rng, pick, 32)]
    for kind in kinds:
        idle = IDLE if mode == "min" else IDLE + rng.choice((0, 1, 17, 500, 40_000))
        if kind == "good":
            cases.append(good(rng, pick, lengths.pop() if lengths else rng.randint(1, 7), idle))
            continue
        x = [rng.randrange(256) for _ in range(rng.randint(1, 7))]
        runs = request(x, pick, check_byte(x) ^ (1 << rng.randrange(8) if kind == "check" else 0))
        if kind == "leader":
            runs[0] = (1, rng.choice((8700, 9200, 9900, 10_200, 7700, 11_000)))
        elif kind == "short":
            j = rng.randrange(2, len(runs) - 1)
            while not runs[j - 1][0]:
                j -= 1
            runs = runs[:j]
        elif kind == "run":
            j = rng.randrange(1, len(runs) - 1)
            k = 2 if runs[j][1] >= 2200 else 1
            runs[j] = (runs[j][0], rng.choice((k * 1100 - 100, k * 1100 + 400)))
        cases.append((kind, runs, None, idle))
    return cases


def damages(seed, mode):
    """Every kind of damage I could think of. After each one comes a good message."""
    rng = random.Random(seed)
    pick = timing(mode, rng)
    u = lambda k: pick(1100 * k, 1100 * k + 300)      # noqa: E731
    x = [0xCA, 0x35]
    base = lambda: request(x, pick)                   # noqa: E731
    bad = []

    def add(name, runs, idle=IDLE):
        bad.append((name, runs, None, idle))

    def patched(j, *new):
        runs = base()
        j %= len(runs)
        return runs[:j] + list(new) + runs[j + 1:]

    last = len(base()) - 1
    for ns in (400, 1250, 2350, 8600, 8700, 9200, 9900, 10_050, 13_300, 20_000):
        add("leader %d" % ns, patched(0, (1, ns)))
    add("leader on B", patched(0, (2, u(8))))
    add("leader on both", patched(0, (3, u(8))))
    add("leader B, then A", [(2, 300)] + base())
    add("leader A, both, A", patched(0, (1, 4000), (3, 400), (1, 4500)))
    add("leader interrupted", patched(0, (1, 4000), (0, 300), (1, 4500)))
    add("leader then B", patched(1, (2, u(1))))
    add("leader then both", patched(1, (3, u(1))))
    for j in (1, 2, 3, 4, 5, 2 + 16 * 2 + 12, last - 4, last - 3, last - 2, last - 1):
        m = base()[j][0]
        k = 2 if (j - 2) % 4 == 2 and j > 1 else 1
        for ns in (1100 * k - 100, 1100 * k + 400, 300, 1100 * (3 - k), 7000):
            add("run %d %d ns" % (j, ns), patched(j, (m, ns)))
    for ns in (13_100, 13_600, 12_100, 9000, 5000, 2350, 1250, 14_500, 45_000, 300_000):
        add("seal %d" % ns, patched(last, (2, ns)))
    add("seal on A", patched(last, (1, u(12))))
    add("seal on both", patched(last, (3, u(12))))
    add("seal moves to A", patched(last, (2, u(12)), (1, 1200)))
    add("seal moves to both", patched(last, (2, u(12)), (3, 1200)))
    add("seal changes lanes", patched(last, (2, 6000), (1, 1200), (2, 6100)))
    add("seal in place of an exit lane", base()[:4] + [(2, u(12))])
    add("seal in place of an overlap", base()[:3] + [(2, u(12))])
    add("two seals", base()[:-1] + [(2, 5000), (0, u(1)), (2, u(12))])
    add("a wrong seal, then a good one", base()[:-1] + [(2, 13_600), (0, u(1)), (2, u(12))])
    for j in range(2, 6):
        m = base()[j][0]
        others = [o for o in range(4) if o != m]
        for o in others:
            if o not in (1, 2) or m not in (1, 2):
                add("run %d mask %d" % (j, o), patched(j, (o, base()[j][1])))
        for o in others:
            add("run %d broken by %d" % (j, o), patched(j, (m, 400), (o, 300), (m, 500 if j != 4 else 1600)))
        add("run %d missing" % j, patched(j))
        add("run %d twice" % j, patched(j, (m, u(1)), (0 if m else 1, u(1)), (m, u(1))))
    for j in (1, 3, 4, 5, 11, 17, 19, 20, 33, 35, 49):
        runs = base()[:j]
        add("ends after %d runs" % j, runs)
        add("ends after %d runs, last one short" % j, runs[:-1] + [(runs[-1][0], 400)])
    for g in (1, 2, 3, 5, 6, 7):
        add("%d groups" % g, base()[:2 + 4 * g] + base()[-1:])
        add("%d groups less" % g, base()[:-1 - 4 * g] + base()[-1:])
    add("no bytes", [(1, u(8)), (0, u(1)), (2, u(12))])
    for c in (0, 1, 255):
        add("one byte %d" % c, [(m, u(k)) for m, k in frame([c])])
    for n in (33, 34, 40):
        long = [rng.randrange(256) for _ in range(n)]
        add("%d payload bytes" % n, request(long, pick))
    for bit in range(8):
        add("check bit %d" % bit, request(x, pick, check_byte(x) ^ 1 << bit))
    add("answer sent as a request", [((0, 2, 1, 3)[m], u(k)) for m, k in frame([check_byte(x), *x], True)])
    add("masks of the other side", [((0, 2, 1, 3)[m], u(k)) for m, k in frame([check_byte(x), *x])])
    add("only a pulse", [(1, 300)])
    add("only a pulse on B", [(2, 300)])
    add("chatter", [(1 + i % 2, 300) for i in range(60)])
    add("both chatter", [(3 * (i % 2 == 0), 260) for i in range(61)])
    add("stuck low", [(1, 200_000)])
    for ns in (0, 20_000, 49_900):
        # No rearming before 50 us of idle: the good message in the same turn is part of the damage.
        for name, start in (("short", base()[:7]), ("closed", patched(3, (3, 1500))), ("bad sum", request(x, pick, 9))):
            if ns:
                add("%s, %d ns idle, good" % (name, ns), start + [(0, ns)] + base())
            else:
                add("%s, good at once" % name, start + [(0, 1200)] + base())
    cases = []
    for case in bad:
        cases += [case, good(rng, pick, idle=IDLE, name="after " + case[0] + ",")]
    return cases


def sweep(seed, phase):
    """Every kind of run at its exact limits, and 100 ns outside."""
    rng = random.Random(seed)
    cases = []
    x = [0x1B, 0xE4]
    for j, k in ((0, 8), (1, 1), (2, 1), (3, 1), (4, 2), (5, 1), (-2, 1), (-1, 12)):
        for off, ok in ((0, 1), (1, 1), (13, 1), (287, 1), (299, 1), (300, 1), (-100, 0), (-101, 0), (-110, 0),
                        (400, 0), (401, 0), (411, 0)):
            runs = request(x, rng.randint)
            runs[j] = (runs[j][0], 1100 * k + off)
            cases.append(("run %d %+d" % (j, off), runs, operation(x) if ok else None, IDLE))
    return cases


def lengths(seed, mode):
    """Every length, plain contents, and pauses long enough to send the bench's chip to sleep."""
    rng = random.Random(seed)
    pick = timing(mode, rng)
    cases = [good(rng, pick, n, 5_000_000 if n % 8 == 0 else IDLE) for n in range(32, 0, -1)]
    for x in ([0], [255], [0] * 32, [255] * 32, [255, 0] * 16, list(range(224, 256)), [1 << i for i in range(8)]):
        cases.append(("plain %d" % len(x), request(x, pick), operation(x), IDLE))
    return cases


EXAMPLE = """50000/A 58800/- 59900/B 61000/AB 62100/B 64300/- 65400/A 66500/AB 67600/A 69800/-
70900/B 72000/AB 73100/B 75300/- 76400/B 77500/AB 78600/A 80800/- 81900/A 83000/AB
84100/A 86300/- 87400/B 88500/AB 89600/B 91800/- 92900/B 94000/AB 95100/A 97300/-
98400/B 99500/AB 100600/A 102800/- 103900/B 105000/AB 106100/B 108300/- 109400/A
110500/AB 111600/A 113800/- 114900/A 116000/AB 117100/B 119300/- 120400/A
121500/AB 122600/B 124800/- 125900/B 139100/-"""
ANSWER = """151100/B 161000/- 162100/B 163200/AB 164300/B 166500/- 167600/A 168700/AB 169800/B
172000/- 173100/B 174200/AB 175300/A 177500/- 178600/B 179700/AB 180800/B 183000/-
184100/A 185200/AB 186300/B 188500/- 189600/A 190700/AB 191800/B 194000/- 195100/B
196200/AB 197300/B 199500/- 200600/B 201700/AB 202800/B 205000/- 206100/A
207200/AB 208300/A 210500/- 211600/A 212700/AB 213800/B 216000/- 217100/B
218200/AB 219300/B 221500/- 222600/A 223700/AB 224800/B 227000/- 228100/A 241300/-"""


def printed(text, pins):
    out = [e.split("/") for e in text.split()]
    out = [(int(t), sum(1 << pins.index(p) for p in w if p != "-")) for t, w in out]
    return [(m, b[0] - a) for (a, m), b in zip(out, out[1:])]


def report(name, result):
    wrong, delays = result
    print("%-28s %s" % (name, "FAIL" if wrong else "pass"),
          "answers start after %d to %d ns" % (min(delays), max(delays)) if delays else "", flush=True)
    for line in wrong[:12]:
        print("    ", line, flush=True)
    return not wrong


# ------------------------------------------------------------------ the tests
def jobs(what, phases):
    for phase in phases if what in ("all", "example") else ():
        yield "example phase %d" % phase, [("example", printed(EXAMPLE, "AB"), [0x50, 0xD1], IDLE)], phase
    for i, phase in enumerate(phases if what in ("all", "runs") else ()):
        for mode, seed in (("vary", 100 + i), ("vary", 200 + i), ("vary", 300 + i), ("min", 400 + i), ("max", 500 + i)):
            yield "forty %s %d phase %d" % (mode, seed, phase), forty(seed, mode), phase
    for i, phase in enumerate(phases if what in ("all", "damage") else ()):
        for mode in ("min", "vary", "max"):
            cases = damages(600 + i, mode)
            for part in range(4):               # pairs of a damaged and a good message
                some = cases[len(cases) // 8 * 2 * part:len(cases) // 8 * 2 * (part + 1) if part < 3 else None]
                yield "damage %s %d/4 phase %d" % (mode, part + 1, phase), some, phase
    for i, phase in enumerate(phases if what in ("all", "lengths") else ()):
        yield "lengths phase %d" % phase, lengths(650 + i, ("vary", "min", "max")[i % 3]), phase
    for phase in phases if what in ("all", "sweep") else ():
        yield "sweep phase %d" % phase, sweep(700 + phase, phase), phase


def run(what="all", phases=PHASES):
    """True if every job passes. Each job is a process of its own, so threads are enough."""
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        work = [(name, pool.submit(talk, cases, phase)) for name, cases, phase in jobs(what, phases)]
        return all([report(name, w.result()) for name, w in work])


def test_the_sheet():
    x = [0x35, 0xCA]
    assert request(x, min) == printed(EXAMPLE, "AB") and decode(request(x, min), False) == x
    assert operation(x) == [0x50, 0xD1] and decode(printed(ANSWER, "BA"), True) == [0x50, 0xD1]


def test_example():
    assert run("example")


def test_forty_requests():
    assert run("runs")


def test_damage():
    assert run("damage", (0, 14))


def test_lengths():
    assert run("lengths")


def test_limits():
    assert run("sweep", (0, 7))


if __name__ == "__main__":
    arguments = [a for a in sys.argv[1:] if not a.startswith("--")]
    chosen = [a.split("=")[1] for a in sys.argv[1:] if a.startswith("--phases=")]
    test_the_sheet()
    sys.exit(not run(arguments[0] if arguments else "all",
                     tuple(map(int, chosen[0].split(","))) if chosen else PHASES))
