"""My own test of candidate.py: a requester and a checker, both written from the sheet.

    python3 test_candidate.py [--mimic DIR] [--runs N] [--seed S] [mix] [damage] [limits] [sheet]
    python3 -m pytest test_candidate.py             (a short selection)

DIR is the unpacked repository. Without --mimic it is taken from $MIMIC, or looked for beside
this file and above it. INVENTED_VERILOG=1 runs the chip's Verilog as well.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
CANDIDATE = HERE / "candidate.py"
QUIET, WIRES = 20000, "ABCD"


def repository():
    places = [os.environ.get("MIMIC")] + [p / d for p in (HERE, *HERE.parents) for d in ("mimic", ".")]
    for place in places:
        if place and (Path(place) / "verif/invented/play.py").is_file():
            return Path(place)
    raise SystemExit("where is the repository? Set MIMIC or give --mimic")


# ---------------------------------------------------------------- the byte rules of the sheet
def pack(x):
    c = (sum((a + 1) * (a + 3 * j) for j, a in enumerate(x)) ^ len(x)) % 256
    return x[::2] + [c] + x[1::2]


def unpack(coded):
    n = len(coded) - 1
    if not 1 <= n <= 32:
        return None
    x = [coded[j // 2 + (0 if j % 2 == 0 else (n + 1) // 2 + 1)] for j in range(n)]
    return x if pack(x) == coded else None


def operate(s, x):
    y = []
    for a in x:
        j = a & 3
        if a & 128:
            s[j] = (a >> 2) & 31
        y.append(s[j] ^ a)
    return y


# ---------------------------------------------------------------- the wire rules of the sheet
def runs(coded):
    """(mask, k) after the leader."""
    result = [(0, 1)]
    for b in coded:
        for v in (b & 15, b >> 4):
            result += [(1 << (v % 4), 1), (15, 1 + (v % 4 == v // 4)), (15 ^ (1 << (v // 4)), 1), (0, 1)]
    return result + [(8, 12)]


def frame(coded, pick, leader=None):
    """A request as (mask, ns). pick chooses a duration between two limits."""
    leader = leader or pick(5200, 5527)
    u = leader // 8
    return [(1, leader)] + [(m, pick(k * u, k * u + 150)) for m, k in runs(coded)]


def decode(spans, d):
    """The payload of a frame that keeps every rule, else None. Masks are those of the sender."""
    h = 8 + d
    if len(spans) < 3 or spans[0][0] != 1 or not 650 * h <= spans[0][1] <= 691 * h - 1:
        return None
    u, groups, coded = spans[0][1] // h, spans[2:-1], []
    if len(groups) % 8:
        return None
    for i in range(0, len(groups), 8):
        b = 0
        for half in (0, 1):
            one, _, three, _ = groups[i + 4 * half:i + 4 * half + 4]
            if one[0] not in (1, 2, 4, 8) or 15 ^ three[0] not in (1, 2, 4, 8):
                return None
            b |= (one[0].bit_length() - 1 + 4 * ((15 ^ three[0]).bit_length() - 1)) << 4 * half
        coded.append(b)
    for (mask, ns), (want, k) in zip(spans[1:], runs(coded)):
        if mask != want or not k * u <= ns <= k * u + 150:
            return None
    return unpack(coded)


class Requester:
    """Sends (idle before it, spans) one after the other, each that long after the last edge."""

    def __init__(self, messages):
        self.todo = list(messages)[::-1]
        self.edges, self.low, self.bus = [], 0, 0
        self.begun, self.ended = [], []
        self.at = self.todo[-1][0]

    def step(self, now, changes, wake):
        drive = {}
        for wire, level in changes.items():
            bit = 1 << WIRES.index(wire)
            self.bus = self.bus & ~bit if level else self.bus | bit
        if wake and self.at == now:
            if not self.edges:
                self.begun.append(now)
                t = now
                for mask, ns in self.todo.pop()[1]:
                    self.edges.append((t, mask))
                    t += ns
                self.edges = [(t, 0)] + self.edges[::-1]
            mask = self.edges.pop()[1]
            drive = {w: 0 if mask >> i & 1 else None for i, w in enumerate(WIRES) if (mask ^ self.low) >> i & 1}
            self.low = mask
            self.at = self.edges[-1][0] if self.edges else None
            if not self.edges:
                self.ended.append(now)
        elif changes and not self.edges:
            self.at = now + self.todo[-1][0] if self.todo and not self.bus else None
        return drive, self.at


def judge(requester, trace, messages):
    """What is wrong on the wires, as a list of lines. Every message is judged by the sheet."""
    wrong, last, low, points = [], {}, 0, []
    for t, changes in trace:
        for wire, level in changes.items():
            if t - last.get(wire, -250) < 250:
                wrong.append("%d ns: two edges of %s in %d ns" % (t, wire, t - last[wire]))
            last[wire] = t
            bit = 1 << WIRES.index(wire)
            low = low & ~bit if level else low | bit
        points.append((t, low))
    if low or len(requester.ended) != len(messages):
        wrong.append("the run did not end properly")
    s, delays = [1, 3, 5, 7], []
    limits = requester.begun[1:] + [1 << 62]
    for number, ((_, spans, kind), end, limit) in enumerate(zip(messages, requester.ended, limits)):
        x = decode(spans, 0)
        assert (x is not None) == (kind == "good"), (number, kind, "the test itself is wrong")
        after = [p for p in points if end < p[0] < limit]
        if x is None:
            if after:
                wrong.append("%d (%s): an answer, and it must be silent" % (number, kind))
            continue
        y = operate(s, x)
        if not after:
            wrong.append("%d: no answer to %d bytes" % (number, len(x)))
            continue
        delay = after[0][0] - end
        delays.append(delay)
        turned = {(m << 1 | m >> 3) & 15: m for m in range(16)}         # the answer's pins are B C D A
        spans = [(turned[m], after[i + 1][0] - t) for i, (t, m) in enumerate(after[:-1])]
        if not 4000 <= delay <= 12000 or after[-1][1] or decode(spans, 1) != y:
            wrong.append("%d: a wrong answer to %s after %d ns: %s" % (number, x, delay, spans))
    return wrong, delays


# ---------------------------------------------------------------- messages: (idle, spans, kind)
def chooser(r, mode):
    return {"min": min, "max": max, "vary": r.randint, "ends": lambda a, b: r.choice((a, b))}[mode]


def data(r, n):
    return [r.randrange(256) for _ in range(n)]


def good(r, pick, n, idle=QUIET, leader=None):
    return idle, frame(pack(data(r, n)), pick, leader), "good"


def mix(seed, mode):
    """40 requests, 12 of them damaged, the longest and the shortest among them."""
    r = random.Random(seed)
    pick, result = chooser(r, mode), []
    fixed = {0: 1, 1: 2, 3: 32, 12: 16, 20: 31, 39: 32}
    faults = dict(zip(r.sample([i for i in range(40) if i not in fixed], 12), ["check", "leader", "cut", "timing"] * 3))
    for i in range(40):
        idle = QUIET + (0 if mode != "vary" or r.random() < .5 else r.randrange(60000))
        kind = faults.get(i)
        if kind:
            result.append((idle, damaged(r, pick, kind), kind))
        else:
            result.append(good(r, pick, fixed.get(i) or r.randint(1, 7), idle))
    return result


KINDS = ("check leader long_leader leader_mask cut cut_short pulse timing short_seal long_seal mask seal_mask "
         "wrong_k half_byte only_check no_byte too_long pause second_frame broken_seal second_wire").split()


def damaged(r, pick, kind):
    x = data(r, r.randint(1, 4))
    coded = pack(x)
    if kind == "check":
        while unpack(coded):
            coded[r.randrange(len(coded))] ^= 1 << r.randrange(8)
    if kind == "only_check":
        coded = [r.choice((0, 1, 255))]
    if kind == "no_byte":
        coded = []
    if kind == "too_long":
        coded = pack(data(r, 33))
    spans = frame(coded, pick, r.choice((None, 5200, 5527)))
    u, ks = spans[0][1] // 8, [8] + [k for _, k in runs(coded)]
    if kind == "leader":
        spans[0] = 1, r.choice((5100, 5627, 5850, 6218, 2600, 9000))
    if kind == "long_leader":
        spans[0] = 1, spans[0][1] + r.choice((5333, 10667, 21333))      # 256, 512 and 1,024 clocks more
    if kind == "leader_mask":
        spans[0] = r.choice((2, 4, 8, 3, 9, 15)), spans[0][1]
    if kind in ("cut", "cut_short"):
        j = r.randrange(1, len(spans))
        while not spans[j - 1][0]:
            j -= 1
        spans = spans[:j]
        if kind == "cut_short":                 # and the last run itself is broken off
            spans[-1] = spans[-1][0], r.randint(250, 600)
    if kind == "pulse":
        spans = [(r.choice((1, 2, 4, 8, 15)), r.randint(250, 5000))]
    if kind == "timing":
        j = r.randrange(1, len(spans) - 1)
        spans[j] = spans[j][0], r.choice((ks[j] * u - 100, ks[j] * u + 250))
    if kind == "short_seal":
        spans[-1] = 8, r.choice((12 * u - 100, 12 * u - 400, 5000))
    if kind == "long_seal":
        spans[-1] = 8, r.choice((12 * u + 250, 12 * u + 600, 25000))
    if kind == "mask":
        j = r.randrange(1, len(spans) - 1)
        others = {spans[j - 1][0], spans[j][0], spans[j + 1][0], 0}
        spans[j] = r.choice([m for m in range(16) if m not in others]), spans[j][1]
    if kind == "seal_mask":
        spans[-1] = r.choice((1, 2, 4, 3, 9, 12, 15)), spans[-1][1]
    if kind == "wrong_k":
        j = r.choice([i for i, (m, _) in enumerate(spans) if m == 15])
        spans[j] = 15, pick((3 - ks[j]) * u, (3 - ks[j]) * u + 150)
    if kind == "half_byte":
        del spans[2:6]
    if kind == "pause":
        j = r.choice([i for i, (m, _) in enumerate(spans) if not m])
        spans[j] = 0, r.choice((1500, 5000, 19900))
    if kind == "second_frame":                  # it comes too early, before 20 us of idle
        spans = spans[:-1] + [(8, 7700), (0, 19900)] + frame(pack([1, 2]), pick)
    if kind == "broken_seal":                   # idle for 300 ns in the middle of the seal
        spans[-1:] = [(8, 4000), (0, 300), (8, 12 * u - 4300)]
    if kind == "second_wire":                   # another wire is low too for 300 ns, in a run of one wire or the seal
        j = r.choice([i for i, (m, _) in enumerate(spans) if i and m in (1, 2, 4, 8)] + [len(spans) - 1] * 5)
        mask, ns = spans[j]
        first = r.randint(50, ns - 550)
        spans[j:j + 1] = [(mask, first), (mask | r.choice([m for m in (1, 2, 4, 8) if m != mask]), 300),
                          (mask, ns - first - 300)]
    return spans


def damage(seed, mode):
    """Every kind of damage, and after each a good request at the first moment that is allowed."""
    r = random.Random(seed)
    pick = chooser(r, mode)
    result = [good(r, pick, 2)]
    for kind in r.sample(KINDS, len(KINDS)):
        result += [(QUIET, damaged(r, pick, kind), kind), good(r, pick, r.randint(1, 4))]
    return result


def limits(seed, mode):
    """Good requests, every duration at one of its two limits; and long ones as fast as they may be."""
    r = random.Random(seed)
    result = [good(r, chooser(r, "ends"), r.randint(1, 8), leader=5200 + (seed * 37 + i * 13) % 328) for i in range(30)]
    return result + [good(r, min, 32) for _ in range(3)] + [good(r, max, 32), good(r, min, 32, 2500000)]


# ---------------------------------------------------------------- the worked exchange of the sheet
SHEET = """20000/A 25200/- 25850/B 26500/ABCD 27800/ACD 28450/- 29100/D 29750/ABCD 30400/BCD 31050/- 31700/D
32350/ABCD 33650/ABC 34300/- 34950/D 35600/ABCD 36250/ABD 36900/- 37550/C 38200/ABCD 39500/ABD 40150/-
40800/A 41450/ABCD 42100/ABC 42750/- 43400/D 51200/-""".split()


def sheet(seed, mode):
    points = [(int(t), sum(1 << WIRES.index(w) for w in pins.strip("-"))) for t, pins in (e.split("/") for e in SHEET)]
    spans = [(m, points[i + 1][0] - t) for i, (t, m) in enumerate(points[:-1])]
    assert spans == frame(pack([0x35, 0xCA]), min) and operate([1, 3, 5, 7], [0x35, 0xCA]) == [0x36, 0xD8]
    return [(QUIET, spans, "good")]


def one(make, seed, mode, phase):
    from play import play
    messages = make(seed, mode)
    requester = Requester([m[:2] for m in messages])
    trace, _ = play(requester, CANDIDATE, WIRES, phase=phase, limit=10 ** 9)
    wrong, delays = judge(requester, trace, messages)
    print("%s %-7s seed %d mode %-4s phase %2d: %d messages, %d answers, %s" % (
        "FAIL" if wrong else "ok  ", make.__name__, seed, mode, phase, len(messages), len(delays),
        "; ".join(wrong) or "delay %d to %d ns" % (min(delays), max(delays))), flush=True)
    return not wrong


PHASES = (0, 7, 14, 20)


def test_sheet():
    sys.path.insert(0, str(repository() / "verif/invented"))
    assert one(sheet, 0, "min", 0)


def test_mix():
    sys.path.insert(0, str(repository() / "verif/invented"))
    assert all([one(mix, 1, "vary", 7), one(mix, 2, "min", 14), one(mix, 3, "max", 20)])


def test_damage():
    sys.path.insert(0, str(repository() / "verif/invented"))
    assert one(damage, 1, "vary", 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", nargs="*", default=[])
    parser.add_argument("--mimic", type=Path)
    parser.add_argument("--runs", type=int, default=4)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--jobs", type=int, default=os.cpu_count())
    a = parser.parse_args()
    sys.path.insert(0, str((a.mimic or repository()).resolve() / "verif/invented"))
    tests = {"sheet": sheet, "mix": mix, "damage": damage, "limits": limits}
    work = []
    for name in a.what or tests:
        for i in range(1 if name == "sheet" else a.runs):
            work.append((tests[name], a.seed + i, ("vary", "min", "max")[i % 3], PHASES[(i + i // 4) % 4]))
    with ThreadPoolExecutor(a.jobs) as pool:
        results = list(pool.map(lambda w: one(*w), work))
    print("%d of %d runs right" % (sum(results), len(results)))
    return int(not all(results))


if __name__ == "__main__":
    sys.exit(main())
