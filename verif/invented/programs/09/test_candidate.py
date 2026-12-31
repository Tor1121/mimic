"""Tests of the Mosslight device. Everything here was written from the sheet.

    MIMIC=path/to/mimic python3 -m pytest -q test_candidate.py
    MIMIC=path/to/mimic python3 test_candidate.py plan|nasty|fuzz SEED vary|min|max PHASE
    INVENTED_VERILOG=1 ...                    the same with the chip's Verilog beside the model

MIMIC is the unpacked repository (the default is ./mimic, ../mimic or ../work/mimic).
`plan` is a run of 40 requests like the one BRIEF.md describes. `nasty` is a run in which
every second request is damaged, in every way the sheet lets one think of, and each
damage is followed by a good request. `fuzz` changes good requests at random.
The judge sees nothing but the wires.
"""
import os
from pathlib import Path
import random
import sys

import pytest

HERE = Path(__file__).resolve().parent
ROOT = next((p for p in (Path(os.environ.get("MIMIC", "mimic")), HERE / "mimic", HERE.parent / "mimic",
                         HERE.parent / "work" / "mimic") if (p / "verif/invented/play.py").is_file()), Path("mimic"))
sys.path.insert(0, str(ROOT / "verif" / "invented"))

CANDIDATE = HERE / "candidate.py"
QUIET = 50_000
A, B, BOTH = 1, 2, 3
LEAD = {0: (A, 8), 1: (B, 9)}


# ---- the sheet ------------------------------------------------------------------------

def limits(k):
    return k * 1100, k * 1100 + 300


def packed(x, d):
    return [*x, (sum(x) + 85 * d) % 256]


def answer_to(x):
    return [(2 * a + a // 128) % 256 for a in x]


def frame(coded, d, pick, seal=True):
    """The runs (mask, ns) of these coded bytes."""
    out = [(LEAD[d][0], pick(*limits(LEAD[d][1]))), (0, pick(*limits(2)))]
    p = 0
    for b in coded:
        for i in range(7, -1, -1):
            v = b >> i & 1
            out += [(1 + (v ^ p) * (1 - d) if d == 0 else B, pick(*limits(1 + d * (v ^ p)))), (0, pick(*limits(2)))]
            p = v
    if seal:
        out.append((B, pick(*limits(12))))     # request mask 2 is B, answer mask 1 is B too
    return out


def fits(ns, k):
    return limits(k)[0] <= ns <= limits(k)[1]


def decode(runs, d):
    """The payload of a frame that keeps every rule, or None. The answer pin is B."""
    if len(runs) < 3 or len(runs) % 2 == 0:
        return None
    if runs[0][0] != LEAD[d][0] or not fits(runs[0][1], LEAD[d][1]):
        return None
    if runs[-1][0] != B or not fits(runs[-1][1], 12):
        return None
    if any(m != 0 or not fits(ns, 2) for m, ns in runs[1::2]):
        return None
    p, bits = 0, []
    for m, ns in runs[2:-1:2]:
        if d == 0:
            if m not in (A, B) or not fits(ns, 1):
                return None
            p ^= m == B
        else:
            if m != B or not (fits(ns, 1) or fits(ns, 2)):
                return None
            p ^= fits(ns, 2)
        bits.append(int(p))
    if len(bits) % 8:
        return None
    coded = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    return coded[:-1] if 2 <= len(coded) <= 33 and packed(coded[:-1], d) == coded else None


# ---- the requester and the judge -------------------------------------------------------

class Requester:
    """Sends the frames one after another. The next one starts `rest` ns (at least 50000)
    after the last edge of the exchange before, whoever made it."""

    def __init__(self, cases):
        self.cases, self.queue, self.low, self.sent = list(cases), [], 0, 0
        self.starts = []
        self.next = max(QUIET, self.cases[0][0])

    def begin(self, t):
        _, runs = self.cases[self.sent]
        self.sent += 1
        self.starts.append(t)
        for mask, ns in runs:
            self.queue.append((t, mask))
            t += ns
        if runs[-1][0]:
            self.queue.append((t, 0))

    def step(self, now, changes, wake):
        for wire, level in changes.items():
            bit = 1 << "AB".index(wire)
            self.low = self.low & ~bit if level else self.low | bit
        drive = {}
        if wake and self.next == now:
            if not self.queue:
                self.begin(now)
            _, mask = self.queue.pop(0)
            drive = {w: 0 if mask >> i & 1 else None for i, w in enumerate("AB")}
            self.next = self.queue[0][0] if self.queue else None
        if changes and not self.queue:
            self.next = None if self.low or self.sent == len(self.cases) else now + self.cases[self.sent][0]
        return drive, self.next


def judge(trace, end, cases):
    """Reads the capture alone, by the sheet, then compares it with what was sent."""
    last, low, seen, groups = 0, 0, {}, []
    for t, changes in trace:
        for wire in changes:
            assert t - seen.get(wire, -250) >= 250, "edges too close at %d" % t
            seen[wire] = t
        if low == 0 and t - last >= QUIET:
            groups.append([])
        else:
            groups[-1].append((low, t - last))
        for wire, level in changes.items():
            bit = 1 << "AB".index(wire)
            low = low & ~bit if level else low | bit
        last = t
    assert low == 0 and end - last >= QUIET
    assert len(groups) == len(cases)
    answers, delays = [], []
    for i, (group, (_, runs)) in enumerate(zip(groups, cases)):
        runs = runs[:-1] if runs[-1][0] == 0 else runs
        assert group[:len(runs)] == runs, "request %d was disturbed" % i
        closed = next((j + 1 for j, (m, ns) in enumerate(group) if m == B and fits(ns, 12)
                       and (j + 1 == len(group) or group[j + 1][0] == 0)), len(group))
        x = decode(group[:closed], 0)
        rest = group[closed:]
        if x is None:
            assert len(group) == len(runs), "request %d must get silence" % i
            answers.append(None)
            continue
        assert closed == len(runs), "the test sends nothing after a valid request"
        assert len(rest) > 1, "request %d got no answer" % i
        assert rest[0][0] == 0 and 12000 <= rest[0][1] <= 30000, "request %d: answer after %d" % (i, rest[0][1])
        assert decode(rest[1:], 1) == answer_to(x), "request %d: wrong answer" % i
        answers.append(answer_to(x))
        delays.append(rest[0][1])
    return answers, delays


def run(cases, phase=0):
    from play import play
    trace, end = play(Requester(cases), CANDIDATE, "AB", phase)
    return trace, *judge(trace, end, cases)


# ---- what is sent ----------------------------------------------------------------------

def picker(rnd, mode):
    return {"min": min, "max": max, "vary": rnd.randint}[mode]


def wrong(rnd, k, others=()):
    """A duration at least 100 ns outside k's range and at least 100 ns from the other ranges."""
    lo, hi = limits(k)
    while True:
        ns = rnd.choice((lo - 100, hi + 100, rnd.randint(max(300, lo - 900), lo - 100), rnd.randint(hi + 100, hi + 900)))
        if all(not limits(o)[0] - 100 < ns < limits(o)[1] + 100 for o in others):
            return ns


def payload(rnd, n):
    style = rnd.randrange(6)
    if style == 0:
        return [rnd.choice((0, 255))] * n
    if style == 1:
        return [rnd.choice((0, 255, 128, 127, 1)) for _ in range(n)]
    return [rnd.randrange(256) for _ in range(n)]


def plan(seed, mode):
    """40 requests: 28 good ones of 1 to 32 bytes and 12 damaged ones."""
    rnd = random.Random(seed)
    pick = picker(random.Random(seed + 1), mode)
    fixed = {0: 1, 1: 2, 3: 32, 5: 3, 6: 4, 9: 8, 12: 16, 28: 1, 35: 1, 39: 5}
    bad = dict(zip(rnd.sample([i for i in range(40) if i not in (0, 1, 3, 5, 6, 8, 9, 12, 16, 24, 28, 32, 35, 39)], 12),
                   ["check", "unknown", "short", "timing"] * 3))
    for i in range(40):
        x = payload(rnd, fixed.get(i, rnd.randint(1, 7)))
        coded = packed(x, 0)
        kind = bad.get(i)
        if kind == "check":
            coded[-1] ^= rnd.randrange(1, 256)
        runs = frame(coded, 0, pick)
        if kind == "unknown":
            runs[0] = rnd.choice(((A, pick(*limits(rnd.choice((7, 9, 10))))), (B, runs[0][1]), (B, pick(*limits(9)))))
        elif kind == "short":
            runs = runs[:rnd.randrange(1, len(runs) - 1)]
        elif kind == "timing":
            j = rnd.randrange(1, len(runs) - 1)
            runs[j] = (runs[j][0], wrong(rnd, 2 if runs[j][0] == 0 else 1))
        yield QUIET, runs


def damages(rnd, pick):
    """Name and runs of one example of each kind of damage."""
    n = rnd.choice((1, 1, 2, 3, 5))
    x = payload(rnd, n)
    good = frame(packed(x, 0), 0, pick)

    def at(j, *runs):
        return good[:j] + list(runs) + good[j + 1:]
    bits = list(range(2, len(good) - 1, 2))
    gaps = list(range(1, len(good) - 1, 2))
    j, g, last = rnd.choice(bits), rnd.choice(gaps), len(good) - 1
    m, ns = good[j]
    other = 3 - m
    for ns_ in (8700, 9200, 9900, 10200, 7700, 1100, 13200, 13500, 2200):
        yield "leader of %d" % ns_, at(0, (A, ns_))
    yield "leader on B", at(0, (B, good[0][1]))
    yield "leader of an answer", at(0, (B, 9900))
    yield "leader on both", at(0, (BOTH, good[0][1]))
    yield "leader changes over", at(0, (A, 4400), (B, 4500))
    yield "leader ends on both", at(0, (A, 8300), (BOTH, 600))
    yield "leader with a hole", at(0, (A, 4000), (0, 300), (A, 4600))
    yield "leader with a hole and another wire", at(0, (A, 4000), (0, rnd.choice((1, 20, 60, 150, 240))), (B, 4700))
    yield "a pulse before the leader", [(A, 300), (0, 2300)] + good
    yield "a pulse on B before the leader", [(B, 260), (0, 49_900)] + good
    for gap in (gaps[0], gaps[-1], g):
        for ns_ in (2100, 2600, 1200, 300, 20, 3300):
            yield "gap %d of %d" % (gap, ns_), at(gap, (0, ns_))
    yield "gap with a pulse", at(g, (0, 1000), (A, 250), (0, 1050))
    yield "gap with a pulse on B", at(g, (0, 300), (B, 250), (0, 1800))
    for bit in (bits[0], bits[-1], j):
        for ns_ in (1000, 1500, 2300, 250, 12_000):
            yield "bit %d of %d" % (bit, ns_), at(bit, (good[bit][0], ns_))
    yield "both wires for a bit", at(j, (BOTH, ns))
    yield "a bit changes over", at(j, (m, 600), (other, ns - 600))
    yield "a bit changes over late", at(j, (m, ns - 260), (other, 260))
    yield "a bit changes over, longer", at(j, (m, 1100), (other, 1100))
    yield "a bit with a short hole", at(j, (m, 600), (0, rnd.choice((1, 21, 50, 120))), (other, 600))
    yield "a bit begins on both", at(j, (BOTH, 300), (m, ns - 300))
    yield "a bit ends on both", at(j, (m, ns - 300), (BOTH, 300))
    yield "the other wire inside a bit", at(j, (m, 400), (BOTH, 260), (m, ns - 660))
    yield "a gap missing", good[:g] + good[g + 1:]
    yield "a bit missing", good[:j] + good[j + 2:]
    yield "a bit more", good[:j] + [(A, ns), (0, 2300)] + good[j:]
    yield "seven bits missing", good[:-1 - 14] + good[-1:]
    yield "eight bits missing", good[:-1 - 16] + good[-1:]
    for ns_ in (13_100, 13_600, 12_000, 2200, 11_800, 13_900, 14_300, 26_700, 60_000):
        yield "seal of %d" % ns_, at(last, (B, ns_))
    yield "seal on A", at(last, (A, good[last][1]))
    yield "seal on both", at(last, (BOTH, good[last][1]))
    yield "seal changes over", at(last, (A, 6000), (B, 7300))
    yield "seal changes over late", at(last, (B, 12_900), (A, 300))
    yield "seal with a hole", at(last, (B, 6000), (0, 260), (B, 7000))
    yield "seal with a hole and another wire", at(last, (B, 6000), (0, rnd.choice((1, 30, 100, 220))), (A, 7100))
    yield "seal with the other wire", at(last, (B, 6000), (BOTH, 260), (B, 7000))
    yield "no gap before the seal", good[:last - 1] + good[last:]
    yield "a long gap before a short seal", at(last - 1, (0, 2600), (B, rnd.choice((11_700, 11_900, 12_050))))[:-1]
    yield "no seal", good[:-1]
    yield "cut in a bit", good[:j] + [(m, 700)]
    yield "a leader only", good[:1]
    yield "leader, gap, seal", good[:2] + good[-1:]
    yield "a seal only", good[-1:]
    yield "wrong check", frame([*x, (sum(x) + rnd.randrange(1, 256)) % 256], 0, pick)
    yield "check of an answer", frame(packed(x, 1), 0, pick)
    yield "one byte, zero", frame([0], 0, pick)
    yield "one byte", frame([rnd.randrange(1, 256)], 0, pick)
    yield "an answer as request", frame(packed(x, 1), 1, pick)
    yield "33 bytes and a right check", frame(packed(payload(rnd, 33), 0), 0, pick)
    yield "a pause that is too short, then a good request", good[:j] + [(m, ns), (0, 49_900)] + good
    yield "a closed bad request, then a good one", at(j, (m, 1000)) + [(0, 49_900)] + good
    yield "a bad request and a good one at once", at(j, (m, 1000)) + [(0, 15_000)] + good


def many(rnd, pick):
    for n in (34, 65, 130):
        yield "%d bytes and a right check" % n, frame(packed(payload(rnd, n), 0), 0, pick)


def sendable(runs):
    """No two edges of a pin closer than 250 ns, as the sheet promises also for damaged traffic."""
    t, low, seen = 0, 0, {}
    for mask, ns in [*runs, (0, 0)]:
        for bit in (A, B):
            if (low ^ mask) & bit:
                if t - seen.get(bit, -250) < 250:
                    return False
                seen[bit] = t
        t, low = t + ns, mask
    return True


def merged(runs):
    """Neighbours with the same mask are one run on the wire."""
    out = []
    for mask, ns in runs:
        if out and out[-1][0] == mask:
            out[-1] = (mask, out[-1][1] + ns)
        else:
            out.append((mask, ns))
    return out


def nasty(seed, mode, chosen=None):
    """Each damage, in a random order, followed by a good request. Left out: a damage that by chance
    makes another valid request (00 00 00 less eight bits is one), and one that no requester may send."""
    rnd = random.Random(seed)
    pick = picker(random.Random(seed + 1), mode)
    every = list(damages(rnd, pick)) + (list(many(rnd, pick)) if seed % 5 == 0 else [])
    rnd.shuffle(every)
    for name, runs in every:
        if chosen and chosen not in name:
            continue
        runs = merged(runs)
        if decode(runs, 0) is not None or not sendable(runs):
            continue
        yield rnd.choice((QUIET, QUIET, 50_100, 77_777)), runs
        yield QUIET, frame(packed(payload(rnd, rnd.choice((1, 1, 2, 3))), 0), 0, pick)


def fuzz(seed, mode, count=110):
    """Good frames with one to three random changes. What each deserves is read from it by the sheet.
    Left out: durations less than 100 ns outside a limit (INTERFACE.txt), a pause inside a frame
    that begins another request, and traffic after a valid request."""
    rnd = random.Random(seed)
    steps = [1100, 1400, 2200, 2500, 8800, 9100, 13200, 13500, 1000, 1500, 2100, 2600, 250, 600, 700, 300,
             8700, 9200, 13100, 13600, 9900, 3300, 4500, 6000, 48000]
    sent = 0
    while sent < count:
        runs = frame(packed(payload(rnd, rnd.choice((1, 1, 2, 3))), 0), 0, picker(rnd, mode))
        for _ in range(rnd.choice((1, 1, 2, 2, 3))):
            j, what = rnd.randrange(len(runs)), rnd.randrange(6)
            ns = rnd.choice(steps if rnd.random() < .8 else (1, 10, 21, 42, 70, 130, 200))
            mask, (old, long) = rnd.randrange(4), runs[j]
            cut = rnd.randrange(1, max(2, long))
            if what == 0:
                runs[j] = (old, ns)
            elif what == 1:
                runs[j] = (mask, long)
            elif what == 2:
                runs.insert(j, (mask, ns))
            elif what == 3 and len(runs) > 1:
                del runs[j]
            elif what == 4:
                runs[j:j + 1] = [(old, cut), (mask, ns), (old, max(1, long - cut))]
            else:
                runs[j:j + 1] = [(old, cut), (mask, max(1, long - cut))]
        runs = merged(runs)
        while runs and runs[0][0] == 0:
            runs.pop(0)
        while runs and runs[-1][0] == 0:
            runs.pop()
        if not runs or not sendable(runs):
            continue
        if any(m == 0 and ns >= QUIET - 100 for m, ns in runs):
            continue
        if any(0 < limits(k)[0] - ns < 100 or 0 < ns - limits(k)[1] < 100 for _, ns in runs for k in (1, 2, 8, 9, 12)):
            continue
        closed = next((i + 1 for i, (m, ns) in enumerate(runs) if m == B and fits(ns, 12)
                       and (i + 1 == len(runs) or runs[i + 1][0] == 0)), len(runs))
        if closed < len(runs) and decode(runs[:closed], 0):
            continue
        sent += 1
        yield QUIET, runs
        if rnd.random() < .5:
            sent += 1
            yield QUIET, frame(packed(payload(rnd, 1), 0), 0, min)


# ---- the tests -------------------------------------------------------------------------

PRINTED_REQUEST = """
50000/A 58800/- 61000/A 62100/- 64300/A 65400/- 67600/B 68700/- 70900/A 72000/-
74200/B 75300/- 77500/B 78600/- 80800/B 81900/- 84100/B 85200/- 87400/A 88500/-
90700/A 91800/- 94000/B 95100/- 97300/A 98400/- 100600/B 101700/- 103900/B
105000/- 107200/B 108300/- 110500/B 111600/- 113800/B 114900/- 117100/A 118200/-
120400/A 121500/- 123700/A 124800/- 127000/A 128100/- 130300/A 131400/- 133600/A
134700/- 136900/A 138000/- 140200/B 153400/-
"""
PRINTED_ANSWER = """
165400/B 175300/- 177500/B 178600/- 180800/B 183000/- 185200/B 186300/- 188500/B
190700/- 192900/B 195100/- 197300/B 199500/- 201700/B 203900/- 206100/B 208300/-
210500/B 212700/- 214900/B 217100/- 219300/B 220400/- 222600/B 224800/- 227000/B
229200/- 231400/B 233600/- 235800/B 238000/- 240200/B 242400/- 244600/B 246800/-
249000/B 251200/- 253400/B 255600/- 257800/B 260000/- 262200/B 264400/- 266600/B
268800/- 271000/B 273200/- 275400/B 276500/- 278700/B 291900/-
"""


def entries(runs, start):
    out = []
    for mask, ns in runs:
        out.append("%d/%s" % (start, "-AB"[mask]))
        start += ns
    return out + ["%d/-" % start]


def test_the_printed_exchange():
    """The encoder of this file makes the two printed traces, and the chip gives the printed answer."""
    runs = frame([0x35, 0xCA, 0xFF], 0, min)
    assert entries(runs, 50_000) == PRINTED_REQUEST.split()
    assert entries(frame([0x6A, 0x95, 0x54], 1, min), 165_400) == PRINTED_ANSWER.split()
    assert packed([0x35, 0xCA], 0)[-1] == 0xFF and packed(answer_to([0x35, 0xCA]), 1) == [0x6A, 0x95, 0x54]
    _, answers, _ = run([(QUIET, runs)])
    assert answers == [[0x6A, 0x95]]


@pytest.mark.parametrize("mode, seed, phase", [("min", 1, 0), ("max", 2, 7), ("vary", 3, 14), ("vary", 4, 20), ("vary", 5, 3)])
def test_forty_requests(mode, seed, phase):
    _, answers, _ = run(list(plan(seed, mode)), phase)
    assert len(answers) == 40 and answers.count(None) == 12


@pytest.mark.parametrize("mode, seed, phase", [("vary", 11, 0), ("min", 12, 7), ("max", 13, 14), ("vary", 15, 20)])
def test_every_damage(mode, seed, phase):
    _, answers, _ = run(list(nasty(seed, mode)), phase)
    assert all((a is None) == (i % 2 == 0) for i, a in enumerate(answers))


def test_random_changes():
    cases = list(fuzz(7, "vary"))
    _, answers, _ = run(cases, 11)
    assert len(answers) == len(cases) and None in answers


@pytest.mark.parametrize("phase", [0, 7, 14, 20])
def test_every_byte(phase):
    """All 256 values, and the longest message with the largest sums."""
    values = list(range(256))
    random.Random(phase).shuffle(values)
    cases = [(QUIET, frame(packed(values[i:i + 32], 0), 0, min if phase < 10 else max)) for i in range(0, 256, 32)]
    cases += [(QUIET, frame(packed([v] * 32, 0), 0, min)) for v in (0, 255, 127, 128)]
    _, answers, _ = run(cases, phase)
    assert None not in answers


@pytest.mark.parametrize("phase", range(0, 21, 4))
def test_the_first_request(phase):
    """The pause before the first request counts from power-up."""
    good = frame(packed([1, 2], 0), 0, max)

    class Early(Requester):
        def __init__(self, cases, first):
            super().__init__(cases)
            self.next = first
    from play import play
    for first, silent in ((49_900, True), (50_000, False)):
        trace, _ = play(Early([(QUIET, good)], first), CANDIDATE, "AB", phase)
        assert (sum(len(c) for _, c in trace) == len(good) + 1) == silent


def test_it_works_alone():
    text = CANDIDATE.read_text()
    assert "\nALONE = True" in text and text.split("def serve(desk):")[1].split()[0] == "pass"


if __name__ == "__main__":
    what, seed, mode, phase = sys.argv[1], int(sys.argv[2]), sys.argv[3], int(sys.argv[4])
    chosen = sys.argv[5] if len(sys.argv) > 5 else None
    cases = list({"plan": plan, "fuzz": fuzz}[what](seed, mode) if what != "nasty" else nasty(seed, mode, chosen))
    trace, answers, delays = run(cases, phase)
    print("PASS", what, seed, mode, phase, "%d requests, %d answers, %d events, delays %d to %d ns"
          % (len(cases), len(cases) - answers.count(None), len(trace), min(delays), max(delays)))
