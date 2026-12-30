"""Lime Kite: a requester, a passive judge and the cases, all written from the sheet.

    python3 test_candidate.py --repo PATH/mimic              everything, on all processors
    python3 test_candidate.py --repo PATH/mimic trial limits only these groups
    python3 test_candidate.py --repo PATH/mimic --list       the runs and their sizes
    INVENTED_VERILOG=1 python3 test_candidate.py ...         with the chip's Verilog beside the model
    MIMIC=PATH/mimic pytest test_candidate.py                the same runs, one test each

The judge gets the levels on the wires and what the requester meant to send. It decodes both with
the rules of the sheet, to the nanosecond, and knows nothing about the chip.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import random
import subprocess
import sys

HERE = Path(__file__).resolve().parent
WIRES = "AB"
QUIET = 50_000
IDLE = 0


# ---- the sheet ---------------------------------------------------------------------------------

def span(k):
    return 1100 * k, 1100 * k + 300


LEAD, SEAL = {0: 8, 1: 9}, 12
TURN = (12_000, 30_000)


def check(x):
    return sum((j + 1) * a for j, a in enumerate(x)) % 256


def operation(x):
    return [a ^ 90 for a in x]


def encode(coded, d, pick):
    """The runs (mask, ns) of a frame. Bit 0 of a mask is the first pin of the direction."""
    runs = [(1, pick(*span(LEAD[d]))), (0, pick(*span(1)))]
    for b in coded:
        for i in range(7, -1, -1):
            runs += [(1 + (b >> i & 1), pick(*span(2))), (0, pick(*span(1)))]
    return runs + [(2, pick(*span(SEAL)))]


def fits(ns, k):
    lo, hi = span(k)
    return lo <= ns <= hi


def decode(runs, d):
    """The payload of a complete frame, or None."""
    if len(runs) < 3 or len(runs) % 2 == 0:
        return None
    (m, t), (gap, u), (seal, v) = runs[0], runs[1], runs[-1]
    if m != 1 or not fits(t, LEAD[d]) or gap or not fits(u, 1) or seal != 2 or not fits(v, SEAL):
        return None
    bits = []
    for (m, t), (gap, u) in zip(runs[2:-1:2], runs[3:-1:2]):
        if m not in (1, 2) or not fits(t, 2) or gap or not fits(u, 1):
            return None
        bits.append(m - 1)
    if len(bits) % 8:
        return None
    coded = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    if not 2 <= len(coded) <= 33:
        return None
    x = coded[-2::-1]
    return x if coded[-1] == check(x) else None


def received(runs):
    """What a device makes of one stretch between two long idles: it closes at the first release
    to idle from the seal mask, held for the time of the seal, and ignores what follows."""
    for i, (m, t) in enumerate(runs):
        if m == 2 and fits(t, SEAL) and (i + 1 == len(runs) or runs[i + 1][0] == 0):
            return decode(runs[:i + 1], 0)
    return None


def pack(x):
    return x[::-1] + [check(x)]


# ---- the requester -----------------------------------------------------------------------------

class Requester:
    """Sends cases [(name, idle ns before it, runs)] one after another. The idle is counted from the
    last edge on the wires, whoever made it. It sinks A for bit 0 and B for bit 1 of a mask."""

    def __init__(self, cases):
        self.cases = cases
        self.sent = []                  # (name, first fall, end)
        self.queue = []
        self.mine = 0
        self.last = 0
        self.next = cases[0][1]

    def step(self, now, changes, wake):
        drive = {}
        if changes:
            self.last = now
        if wake and now == self.next:
            if not self.queue:
                name, _, runs = self.cases[len(self.sent)]
                t = now
                for m, ns in runs:
                    self.queue.append((t, m))
                    t += ns
                self.queue.append((t, 0))
                self.sent.append((name, now, t))
            _, m = self.queue.pop(0)
            drive = {w: 0 if m >> i & 1 else None for i, w in enumerate(WIRES) if (m ^ self.mine) >> i & 1}
            self.mine = m
            self.last = now
        if self.queue:
            self.next = self.queue[0][0]
        elif len(self.sent) < len(self.cases):
            self.next = self.last + self.cases[len(self.sent)][1]
            if self.next <= now:
                self.next = now + 1
        else:
            self.next = None
        return drive, self.next


# ---- the judge ---------------------------------------------------------------------------------

def judge(trace, sent, cases):
    """None, or what is wrong. Each case must get the one right answer, or silence."""
    levels, mask, edges, recent = dict.fromkeys(WIRES, 1), 0, [], {}
    for t, changes in trace:
        for w, level in changes.items():
            if t - recent.get(w, -250) < 250:
                return "%d ns: edges on %s are too close" % (t, w)
            recent[w] = t
            levels[w] = level
        mask = sum((not levels[w]) << i for i, w in enumerate(WIRES))
        edges.append((t, mask))
    if mask:
        return "a wire stays low"
    if len(sent) != len(cases):
        return "not every request was sent"
    answers = 0
    at, stretch = 0, []                 # runs since the last long idle
    for i, (name, start, end) in enumerate(sent):
        until = sent[i + 1][1] if i + 1 < len(sent) else float("inf")
        while at < len(edges) and edges[at][0] < start:
            at += 1
        idle = start - (edges[at - 1][0] if at else 0)
        if idle >= QUIET:
            stretch = []
        elif stretch:
            stretch.append((0, idle))
        else:
            stretch = [(3, idle)]       # after power-up it never was idle long enough: nothing counts
        closed = received(stretch) is not None or any(m == 2 and fits(t, SEAL) for m, t in stretch)
        own = [e for e in edges[at:] if e[0] <= end]
        stretch += [(m, b - a) for (a, m), (b, _) in zip(own, own[1:])]
        x = None if closed else received(stretch)
        late = [(t, {1: 2, 2: 1}.get(m, m)) for t, m in edges[at + len(own):] if t < until]     # answer pins are BA
        if x is None:
            if late:
                return "%s: silence expected, but an edge %d ns after the end" % (name, late[0][0] - end)
            continue
        answers += 1
        if not late:
            return "%s: no answer" % name
        if not TURN[0] <= late[0][0] - end <= TURN[1]:
            return "%s: the answer starts after %d ns" % (name, late[0][0] - end)
        runs = [(m, b - a) for (a, m), (b, _) in zip(late, late[1:])]
        y = decode(runs, 1)
        if y != operation(x):
            return "%s: request %s, answer %s, runs %s" % (name, x, y, runs)
    return answers


# ---- the cases ---------------------------------------------------------------------------------

def picker(mode, rng):
    return {"min": min, "max": max, "vary": rng.randint, "ends": lambda a, b: rng.choice((a, b))}[mode]


def good(name, x, pick, idle=QUIET):
    return name, idle, encode(pack(x), 0, pick)


def outside(k, rng):
    """An illegal duration, 100 ns from the legal ones."""
    lo, hi = span(k)
    return rng.choice((lo - 100, hi + 100))


def trial(seed, mode):
    """40 requests like those the brief describes: all lengths, 12 of them damaged."""
    rng = random.Random(seed)
    pick = picker(mode, random.Random(seed + 1))
    damage = dict(zip(rng.sample([i for i in range(40) if i not in (0, 1, 3, 39)], 12),
                      ["check", "leader", "short", "timing", "seal", "bits"] * 2))
    cases = []
    for i in range(40):
        n = {0: 1, 1: 2, 3: 32, 6: 32, 12: 16, 24: 31, 39: 5}.get(i, rng.randint(1, 9))
        x = [rng.randrange(256) for _ in range(n)]
        kind = damage.get(i, "ok")
        coded = pack(x)
        if kind == "check":
            coded[rng.randrange(len(coded))] ^= 1 << rng.randrange(8)
        runs = encode(coded, 0, pick)
        if kind == "leader":
            runs[0] = (1, rng.choice((8700, 9200, 9900, 10_200, 6600, 11_000, 5000)))
        elif kind == "short":
            runs = runs[:rng.randrange(1, len(runs) - 1) // 2 * 2 + 1]
        elif kind == "timing":
            j = rng.randrange(1, len(runs) - 1)
            runs[j] = (runs[j][0], outside(2 if j % 2 == 0 else 1, rng))
        elif kind == "seal":
            runs[-1] = rng.choice(((2, 13_100), (2, 13_600), (1, 13_300)))
        elif kind == "bits":
            cut = 2 * rng.randrange(1, 8)
            runs = runs[:-1 - cut] + runs[-1:]
        cases.append(("%d %s n=%d" % (i, kind, n), QUIET if rng.random() < .7 else rng.randint(QUIET, 90_000), runs))
    return cases


def damaged(seed, mode):
    """Every kind of damage, each followed by a good request as early as the sheet allows."""
    rng = random.Random(seed)
    pick = picker(mode, random.Random(seed + 1))
    cases = []

    def bad(name, runs, idle=QUIET):
        cases.append((name, idle, runs))
        cases.append(good("after " + name, [rng.randrange(256) for _ in range(rng.randint(1, 3))], pick))

    def fresh(n=None):
        return encode(pack([rng.randrange(256) for _ in range(n or rng.randint(1, 4))]), 0, pick)

    def at(runs, j, run):
        return runs[:j] + [run] + runs[j + 1:]

    for ns in (250, 900, 2300, 5000, 8600, 8700, 9200, 9300, 10_000, 13_300, 20_000):
        bad("leader %d" % ns, at(fresh(), 0, (1, ns)))
    for ns in (250, 2300, 8600, 8700, 8900, 9200, 13_300, 60_000):
        bad("only a leader %d" % ns, [(1, ns)])
    bad("only B 8900", [(2, 8900)])
    bad("leader on B", at(fresh(), 0, (2, 8900)))
    bad("leader on both", at(fresh(), 0, (3, 8900)))
    bad("only a seal", [(2, 13_300)])
    bad("a seal after the leader", [(1, 8900), (0, 1200), (2, 13_300)])
    for ns in (250, 500, 1000, 1500, 2300, 3300, 12_000, 49_900):
        runs = fresh()
        for j in (1, 3, len(runs) // 4 * 2 + 1, len(runs) - 2):
            bad("gap %d of %d is %d" % (j, len(runs), ns), at(fresh(len(runs) // 16 - 1), j, (0, ns)))
    for ns in (250, 1000, 1200, 2000, 2100, 2600, 2700, 3400, 4500, 5000, 6700, 9000, 12_500, 13_100, 13_600, 20_000):
        runs = fresh(2)
        for j in (2, 16, len(runs) - 3):
            for m in (1, 2):
                bad("low %d of %d is %d on %d" % (j, len(runs), ns, m), at(runs, j, (m, ns)))
    for m in (1, 2):
        bad("a bit as long as a seal on %d" % m, at(fresh(2), 10, (m, 13_300)))
    for m, ns in ((2, 250), (2, 2300), (2, 9000), (2, 13_000), (2, 13_100), (2, 13_600), (2, 14_000), (2, 30_000),
                  (2, 60_000), (1, 13_300), (3, 13_300)):
        bad("seal %d on %d" % (ns, m), fresh()[:-1] + [(m, ns)])
    for j in (2, 9 * 2, 16 * 2):
        bad("both wires at %d" % j, at(fresh(2), j, (3, 2300)))
        for split in ((250, 2050), (1150, 1150), (1800, 500), (2050, 250)):
            for masks in ((1, 2), (2, 1), (3, 1), (1, 3), (3, 2), (2, 3)):
                runs = fresh(2)
                bad("low %d is %s for %s" % (j, masks, split), runs[:j] + list(zip(masks, split)) + runs[j + 1:])
        for masks in ((1, 2, 1), (2, 1, 2), (1, 3, 1), (2, 3, 2), (1, 3, 2)):
            runs = fresh(2)
            bad("low %d is %s" % (j, masks), runs[:j] + list(zip(masks, (900, 250, 1150))) + runs[j + 1:])
        runs = fresh(2)
        bad("two bits without a gap at %d" % j, runs[:j + 1] + [(3 - runs[j][0], 2300)] + runs[j + 1:])
    for cut in ((8000, 250, 650), (4000, 250, 4650), (8650, 250)):
        masks = (1, 3, 1) if len(cut) == 3 else (1, 2)
        bad("leader %s %s" % (masks, cut), list(zip(masks, cut)) + fresh()[1:])
        bad("only a leader %s %s" % (masks, cut), list(zip(masks, cut)))
    for cut in ((2, 6000), (3, 250), (2, 7050)), ((2, 13_050), (3, 250)), ((3, 250), (2, 13_050)), \
            ((2, 6000), (1, 250), (2, 7050)), ((2, 13_300), (1, 2300)), ((2, 13_300), (3, 13_300)):
        bad("seal %s" % (cut,), fresh()[:-1] + list(cut))
    x = [0, 255, 3]
    for i in range(1, 25):
        whole = encode(pack(x), 0, pick)
        bad("%d bits less" % i, whole[:-1 - 2 * i] + whole[-1:])
    for i in range(1, 9):
        whole = encode(pack(x), 0, pick)
        more = [r for _ in range(i) for r in ((1, pick(*span(2))), (0, pick(*span(1))))]
        bad("%d bits more" % i, whole[:-1] + more + whole[-1:])
    for v in (0, 1, 90, 255):
        bad("one coded byte %d" % v, encode([v], 0, pick))
    for i in (8, 1, 7):
        bad("check wrong by %d" % (1 << i - 1), encode(pack(x)[:-1] + [check(x) ^ 1 << i - 1], 0, pick))
    bad("check for the other order", encode([1, 2, 3, check([3, 2, 1])], 0, pick))
    for j in range(1, 40, 3):
        bad("broken off after %d" % j, fresh(2)[:j])
    bad("two seals", fresh()[:-1] + [(2, 13_100), (0, 1200), (2, 13_300)])
    bad("damage, seal, then a good one at once",
        at(fresh(), 4, (1, 3000)) + [(0, 1200)] + encode(pack([7]), 0, pick))
    bad("a good one 49900 ns after a broken one", fresh()[:5] + [(0, 49_900)] + encode(pack([7]), 0, pick))
    cases.append(good("good, but only 49900 ns after an answer", [1, 2, 3], pick, QUIET - 100))
    cases.append(good("after that", [1, 2, 3], pick))
    for ns in (250, 270, 330, 420):
        for m in (1, 2, 3):
            bad("a pulse of %d on %d" % (ns, m), [(m, ns)])
    for ns in (250, 1200, 2300):
        cases.append(("a pulse of %d" % ns, QUIET, [(rng.choice((1, 2, 3)), ns)]))
        cases.append(good("good, but only 49900 ns after a pulse", [1, 2, 3], pick, QUIET - 100))
        cases.append(good("after that", [1, 2, 3], pick))
    return cases


def lengths(seed, mode):
    """All 32 lengths, and too many bytes."""
    rng = random.Random(seed)
    pick = picker(mode, random.Random(seed + 1))
    cases = [good("n=%d" % n, [rng.randrange(256) for _ in range(n)], pick) for n in range(1, 33)]
    rng.shuffle(cases)
    for n in (33, 34, 36, 60):
        cases.append(good("n=%d, too long" % n, [rng.randrange(256) for _ in range(n)], pick))
        cases.append(good("after n=%d" % n, [rng.randrange(256) for _ in range(3)], pick))
        cases.append(("n=%d, broken off" % n, QUIET, encode(pack([9] * n), 0, pick)[:-4]))
        cases.append(good("after that", [rng.randrange(256) for _ in range(32)], pick))
    return cases


def sums(seed, mode):
    """The payloads that take the chip longest or shortest to add up, in both directions."""
    rng = random.Random(seed)
    pick = picker(mode, random.Random(seed + 1))
    cases = []
    for v in (0, 255, 90, 165, 1, 128):
        for n in (1, 2, 32):
            cases.append(good("%d times %d" % (n, v), [v] * n, pick))
    # sums that stay at 0 (256 turns) while the bytes are large, for the request and for the answer
    cases.append(good("sum 0, then 255", [255] * 30 + [1, 255], pick))
    cases.append(good("sum 255, then 0", [0] * 31 + [255], pick))
    cases.append(good("answer sum 0, then 255", [165] * 30 + [1 ^ 90, 165], pick))
    cases.append(good("answer sum 255, then 0", [90] * 31 + [165], pick))
    for n in (2, 9, 31):
        cases.append(good("half and half", [128, 128 ^ 90] * (n // 2) + [255] * (n % 2), pick))
    rng.shuffle(cases)
    return cases


def values(seed, mode):
    """Every value of a byte, eight at a time."""
    rng = random.Random(seed)
    pick = picker(mode, random.Random(seed + 1))
    x = list(range(256))
    rng.shuffle(x)
    return [good("values %d" % i, x[i:i + 8], pick) for i in range(0, 256, 8)]


def limits(seed, mode):
    """Every duration at its limits and 100 ns outside, for one run at a time or for all of a kind."""
    rng = random.Random(seed)
    base = {"vary": lambda a, b: (a + b) // 2}.get(mode) or picker(mode, rng)
    cases = []
    for name, k, where in (("leader", 8, [0]), ("gap", 1, [1]), ("gap", 1, [17]), ("gap", 1, [-2]), ("low", 2, [2]),
                           ("low", 2, [16]), ("low", 2, [-3]), ("seal", 12, [-1]), ("all gaps", 1, range(1, 34, 2)),
                           ("all lows", 2, range(2, 34, 2))):
        lo, hi = span(k)
        for ns in (lo, hi, lo - 100, hi + 100, lo + 1, hi - 1, lo - 121, hi + 121):
            runs = encode(pack([rng.randrange(256)]), 0, base)
            for j in where:
                runs[j] = (runs[j][0], ns)
            cases.append(("%s %s %d" % (name, list(where)[:1], ns), rng.choice((QUIET, QUIET + 13)), runs))
    rng.shuffle(cases)
    cases.append(good("last", [1], base))
    return cases


def allowed(runs):
    """Is this damage one the tests may send? No duration within 100 ns outside a limit, and 250 ns
    between two edges of a pin."""
    last, t, before = [-250, -250], 0, 0
    for m, ns in runs + [(0, QUIET)]:
        for i in (0, 1):
            if (m ^ before) >> i & 1:
                if t - last[i] < 250:
                    return False
                last[i] = t
        for lo, hi in map(span, (1, 2, LEAD[0], SEAL)):
            if lo - 100 < ns < lo or hi < ns < hi + 100:
                return False
        before = m
        t += ns
    return True


def mutated(runs, rng, pick):
    """One to three changes: other durations or masks, runs taken out, put in or cut in two."""
    runs = list(runs)
    for _ in range(rng.choice((1, 1, 1, 2, 3))):
        if not runs:
            break
        j = rng.choice((0, 1, len(runs) - 1, len(runs) - 2)) if rng.random() < .25 else rng.randrange(len(runs))
        j %= len(runs)
        m, ns = runs[j]
        kind = rng.randrange(9)
        if kind == 0:
            runs[j] = m, rng.choice((250, 1000, 1500, 2100, 2600, 8700, 9200, 13_100, 13_600, rng.randrange(250, 16_000)))
        elif kind == 1:
            runs[j] = rng.randrange(4), ns
        elif kind == 2:
            del runs[j]
        elif kind == 3:
            runs.insert(j, (rng.randrange(4), rng.choice((250, *(pick(*span(k)) for k in (1, 2, 8, 12))))))
        elif kind == 4:
            runs = runs[:j]
        elif kind == 5:
            runs = runs[j:]
        elif kind == 6 and ns >= 600:
            cut = rng.randrange(250, ns - 249)
            runs[j:j + 1] = [(m, cut), (rng.randrange(4), ns - cut)]
        elif kind == 7 and ns >= 900:
            cut = rng.randrange(250, ns - 499)
            runs[j:j + 1] = [(m, cut), (rng.randrange(4), 250), (m, ns - cut - 250)]
        elif kind == 8:
            runs[j] = {1: 2, 2: 1}.get(m, m), ns
    result = []
    for m, ns in runs:
        if result and result[-1][0] == m:
            result[-1] = m, result[-1][1] + ns
        else:
            result.append((m, ns))
    while result and result[0][0] == IDLE:
        result.pop(0)
    while result and result[-1][0] == IDLE:
        result.pop()
    return result


def fuzz(seed, mode):
    """Random damage. The judge decides from the sheet whether each one still is a good request."""
    rng = random.Random(seed)
    pick = picker(mode, rng)
    cases = []
    while len(cases) < 150:
        runs = encode(pack([rng.randrange(256) for _ in range(rng.choice((1, 1, 2, 3)))]), 0, pick)
        if rng.random() < .7:
            runs = mutated(runs, rng, pick)
            if not runs or not allowed(runs) or any(m == IDLE and ns >= QUIET - 100 for m, ns in runs):
                continue
        cases.append(("%d %s" % (len(cases), runs), rng.choice((QUIET, QUIET, QUIET + rng.randrange(3000), QUIET - 100)), runs))
    return cases


GROUPS = {
    "trial": (trial, [(s, m) for m in ("vary", "min", "max", "ends") for s in range({"vary": 24}.get(m, 6))]),
    "damaged": (damaged, [(1, "vary"), (2, "min"), (3, "max"), (4, "ends")]),
    "lengths": (lengths, [(1, "min"), (2, "max"), (3, "vary")]),
    "sums": (sums, [(1, "min"), (2, "max"), (3, "vary")]),
    "values": (values, [(1, "min"), (2, "vary")]),
    "fuzz": (fuzz, [(s, m) for m in ("vary", "ends") for s in range(3)]),
    "limits": (limits, [(s, m) for m in ("vary", "min", "max") for s in range(4)]),
}
PHASES = (0, 7, 14, 20, 3, 10, 17, 5, 12, 19)


def jobs(groups=()):
    result = []
    for group, (_, runs) in GROUPS.items():
        for i, (seed, mode) in enumerate(runs):
            if not groups or group in groups:
                result.append((group, seed, mode, PHASES[(i + seed) % len(PHASES)]))
    return result


def the_sheets_example():
    """The printed exchange, through the encoder and the decoder of this file."""
    x = [0x35, 0xCA]
    request, answer = encode(pack(x), 0, min), encode(pack(operation(x)), 1, min)
    assert pack(x) == [0xCA, 0x35, 0xC9] and pack(operation(x)) == [0x90, 0x6F, 0x8F]
    assert 50_000 + sum(ns for _, ns in request) == 152_300
    assert 164_300 + sum(ns for _, ns in answer) == 267_700
    assert decode(request, 0) == x and decode(answer, 1) == operation(x)
    assert [m for m, _ in request[2:18:2]] == [2, 2, 1, 1, 2, 1, 2, 1]


def the_judge_notices():
    """An ideal device passes the judge, and every kind of wrong one is refused."""
    x, rng = [1, 2, 200], random.Random(5)
    cases = [good("a", x, min), ("b", QUIET, encode(pack(x)[:-1] + [0], 0, max)), good("c", x, max)]

    def play_out(answer, delay=12_000, silent=False, to_b=False):
        trace, sent, t, before = [], [], 0, 0

        def run(start, runs, swap):
            nonlocal t, before
            t = start
            for m, ns in runs + [(0, 0)]:
                m = {1: 2, 2: 1}.get(m, m) if swap else m
                trace.append((t, {w: int(not m >> i & 1) for i, w in enumerate(WIRES) if (m ^ before) >> i & 1}))
                before = m
                t += ns
        for name, idle, runs in cases:
            start = t + idle
            run(start, runs, False)
            sent.append((name, start, t))
            if (name != "b" or to_b) and not (silent and name == "c"):
                run(t + delay, answer, True)
        return judge(trace, sent, cases)
    ideal = encode(pack(operation(x)), 1, rng.randint)
    assert play_out(ideal) == play_out(ideal, 30_000) == 2
    assert "starts after" in play_out(ideal, 11_999) and "starts after" in play_out(ideal, 30_001)
    assert "no answer" in play_out(ideal, silent=True)
    assert "silence expected" in play_out(ideal, to_b=True)
    for wrong in (encode(pack(x), 1, min), encode(pack(operation(x))[:-1] + [7], 1, min), encode(pack(operation(x)), 0, min),
                  ideal[:-1] + [(2, 13_501)], ideal[:4] + [(1, 2199)] + ideal[5:], ideal[:-2]):
        assert "answer" in play_out(wrong)
    assert "too close" in play_out(ideal[:2] + [(1, 200), (0, 1200)] + ideal[2:])


def one(group, seed, mode, phase):
    """One run in this process. Returns the number of answers, or raises."""
    from play import play
    cases = GROUPS[group][0](seed, mode)
    requester = Requester(cases)
    trace, _ = play(requester, str(HERE / "candidate.py"), WIRES, phase=phase, limit=200_000_000)
    result = judge(trace, requester.sent, cases)
    if not isinstance(result, int):
        raise AssertionError(result)
    return result, len(cases)


def find(repository):
    sys.path.insert(0, str(Path(repository) / "verif" / "invented"))


def pytest_generate_tests(metafunc):
    if "job" in metafunc.fixturenames:
        metafunc.parametrize("job", jobs(), ids=lambda j: "%s-%s-%s-phase%s" % j)


def test_the_example():
    the_sheets_example()


def test_the_judge():
    the_judge_notices()


def test_run(job):
    find(os.environ["MIMIC"])
    one(*job)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo", type=Path, default=os.environ.get("MIMIC"), help="the unpacked mimic directory")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--one", help="group,seed,mode,phase")
    parser.add_argument("--jobs", type=int, default=os.cpu_count())
    parser.add_argument("groups", nargs="*")
    a = parser.parse_args()
    the_sheets_example()
    the_judge_notices()
    if a.repo:
        find(a.repo)
    if a.one:
        group, seed, mode, phase = a.one.split(",")
        try:
            print("PASS %s: %d answers to %d requests" % (a.one, *one(group, int(seed), mode, int(phase))))
        except (AssertionError, RuntimeError) as error:
            print("FAIL %s: %s" % (a.one, error))
            return 1
        return 0
    todo = jobs(a.groups)
    if a.list:
        for job in todo:
            print(*job, len(GROUPS[job[0]][0](*job[1:3])))
        return 0

    def start(job):
        done = subprocess.run([sys.executable, "-B", __file__, "--repo", str(a.repo), "--one", "%s,%d,%s,%d" % job],
                              capture_output=True, text=True)
        print(done.stdout.strip() or done.stderr.strip()[-600:], done.stderr.strip()[-120:] if done.stdout else "",
              flush=True)
        return done.returncode
    with ThreadPoolExecutor(a.jobs) as pool:
        bad = sum(map(bool, pool.map(start, todo)))
    print("%d of %d runs passed" % (len(todo) - bad, len(todo)))
    return int(bool(bad))


if __name__ == "__main__":
    sys.exit(main())
