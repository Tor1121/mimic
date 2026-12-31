"""Ochre Bell: a requester written from the sheet, a judge of the wires, and the tests.

    python3 test_candidate.py [--seed N] [--mode vary|min|max] [--phase NS]     one run of 40 requests
    python3 test_candidate.py --suite                                           all of them
    pytest test_candidate.py                                                    a short selection

It finds `play` in verif/invented of the repository: set MIMIC to its directory (default: ./mimic
or the directory above). INVENTED_VERILOG=1 runs the chip's Verilog as well.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
for root in (os.environ.get("MIMIC"), HERE / "mimic", HERE.parent, HERE.parent / "mimic"):
    if root and (Path(root) / "verif/invented/play.py").is_file():
        sys.path.insert(0, str(Path(root) / "verif/invented"))
        break
from play import play  # noqa: E402

CANDIDATE = HERE / "candidate.py"
QUIET, UNIT, SLACK = 50_000, 1100, 300


# ---- the sheet: bytes ------------------------------------------------------------------------

def pack(x):
    return x[::2] + [(sum(x) + x[-1] * len(x)) % 256] + x[1::2]


def unpack(coded):
    if not 2 <= len(coded) <= 33:
        return None
    n = len(coded) - 1
    m = (n + 1) // 2
    x = [0] * n
    x[::2], x[1::2] = coded[:m], coded[m + 1:]
    return x if pack(x) == coded else None


def operate(x):
    return [(a - j) % 256 for j, a in enumerate(x)]


# ---- the sheet: wires. A frame is a list of (mask, k), later of (mask, ns) ---------------------

def frame(coded, answer=0):
    runs = [(1, 9 if answer else 8), (0, 1)]
    for b in coded:
        for i in range(4):
            v = b >> 2 * i & 3
            runs += [(1 + v // 2, 1 + v % 2), (0, 1)]
    return runs + [(2, 12)]


def timed(runs, pick):
    return [(mask, k * UNIT + pick(0, SLACK)) for mask, k in runs]


def read(spans, answer=0):
    """The payload of a list of (mask, ns), or None."""
    runs = []
    for mask, ns in spans:
        k = ns // UNIT
        if not k or ns - k * UNIT > SLACK:
            return None
        runs.append((mask, k))
    if len(runs) < 3 or runs[0] != (1, 9 if answer else 8) or runs[-1] != (2, 12) or runs[1] != (0, 1):
        return None
    body = runs[2:-1]
    if len(body) % 8:
        return None
    coded = []
    for i in range(0, len(body), 8):
        b = 0
        for j in range(4):
            (mask, k), gap = body[i + 2 * j], body[i + 2 * j + 1]
            if mask not in (1, 2) or k not in (1, 2) or gap != (0, 1):
                return None
            b |= (2 * (mask - 1) + k - 1) << 2 * j
        coded.append(b)
    return unpack(coded)


# ---- the requester ---------------------------------------------------------------------------

class Requester:
    """Sends requests, each a list of (mask, ns), a pause after the last edge on the wires."""

    def __init__(self, requests, pause=lambda: QUIET):
        self.requests, self.pause = list(requests), pause
        self.queue, self.next, self.low, self.level = [], pause(), 0, 0
        self.sent = 0

    def step(self, now, changes, wake):
        drive = {}
        for wire, level in changes.items():
            bit = 1 << "ABCD".index(wire)
            self.level = self.level & ~bit if level else self.level | bit
        if wake and now == self.next:
            if not self.queue:
                for mask, ns in self.requests[self.sent]:
                    self.queue.append((now, mask))
                    now += ns
                self.queue.append((now, 0))
                self.sent += 1
            _, mask = self.queue.pop(0)
            drive = {w: 0 if mask >> i & 1 else None for i, w in enumerate("ABCD") if (mask ^ self.low) >> i & 1}
            self.low = mask
            self.next = self.queue[0][0] if self.queue else None
        elif changes and not self.queue:
            self.next = now + self.pause() if not self.level and self.sent < len(self.requests) else None
        return drive, self.next


def judge(trace, requests, delays=None):
    """None, or what is wrong. Only the wires count, and the list of what was sent."""
    frames, level, last, edge = [], 0, None, {}
    for now, changes in trace:
        for wire, value in changes.items():
            if now - edge.get(wire, -250) < 250:
                return "edges on %s too close at %d" % (wire, now)
            edge[wire] = now
        if last is None or not level and now - last >= QUIET:
            frames.append([])
        else:
            frames[-1].append((level, now - last))
        for wire, value in changes.items():
            bit = 1 << "ABCD".index(wire)
            level = level & ~bit if value else level | bit
        last = now
    if level:
        return "the wires do not come back to idle"
    if len(frames) != len(requests):
        return "%d frames for %d requests" % (len(frames), len(requests))
    for i, (seen, sent) in enumerate(zip(frames, requests)):
        if seen[:len(sent)] != sent:
            return "request %d was disturbed" % i
        x, rest = read(sent), seen[len(sent):]
        if x is None:
            if rest:
                return "request %d needs silence" % i
            continue
        if not rest:
            return "request %d has no answer" % i
        (mask, delay), reply = rest[0], rest[1:]
        if mask or not 12_000 <= delay <= 30_000:
            return "request %d: answer after %d ns" % (i, delay)
        if delays is not None:
            delays.append((delay, len(x)))
        body = [(m >> 2, ns) for m, ns in reply]
        if any(m & 3 for m, _ in reply) or read(body, 1) != operate(x):
            return "request %d: wrong answer %r" % (i, read(body, 1))
    return None


def run(requests, phase=0, pause=lambda: QUIET, delays=None):
    trace, _ = play(Requester(requests, pause), CANDIDATE, "ABCD", phase=phase, limit=200_000_000)
    return judge(trace, requests, delays)


# ---- what to send ----------------------------------------------------------------------------

def picker(mode, r):
    return {"min": lambda a, b: a, "max": lambda a, b: b, "vary": r.randint}[mode]


def damaged(r, pick, kind=None):
    """A frame that must get silence."""
    x = [r.randrange(256) for _ in range(r.randint(1, 7))]
    good = timed(frame(pack(x)), pick)
    kind = kind or r.choice(DAMAGE)
    body = range(2, len(good) - 1)
    i = r.choice(body)
    mask, ns = good[i]
    if kind == "check":
        bad = timed(frame([b ^ (1 << r.randrange(8)) * (j == (len(x) + 1) // 2) for j, b in enumerate(pack(x))]), pick)
    elif kind == "leader":
        bad = [(1, r.choice((8700, 9200, 9900, 10_000, 7700, 1100, 2200, 13_200)))] + good[1:]
    elif kind == "leader on B":
        bad = [(2, good[0][1])] + good[1:]
    elif kind == "short":           # stops with a release
        bad = good[:r.randrange(1, len(good) - 1, 2)]
    elif kind == "group missing":
        bad = good[:-1 - 2 * r.randint(1, 3)] + good[-1:]
    elif kind == "gap":
        j = r.randrange(1, len(good) - 1, 2)
        bad = good[:j] + [(0, r.choice((250, 600, 1000, 1500, 2200, 5000, 49_900)))] + good[j + 1:]
    elif kind == "pulse":
        j = r.randrange(2, len(good) - 1, 2)
        bad = good[:j] + [(good[j][0], r.choice((250, 1000, 1500, 1800, 2100, 2600, 3300, 13_100)))] + good[j + 1:]
    elif kind == "seal":
        bad = good[:-1] + [(2, r.choice((13_100, 13_600, 12_000, 14_300, 20_000)))]
    elif kind == "seal on A":
        bad = good[:-1] + [(1, good[-1][1])]
    elif kind == "both wires":
        j = r.randrange(0, len(good), 2)
        bad = good[:j] + [(3, good[j][1])] + good[j + 1:]
    elif kind == "C or D":
        j = r.randrange(0, len(good), 2)
        bad = good[:j] + [(good[j][0] | r.choice((4, 8, 12)), good[j][1])] + good[j + 1:]
    elif kind == "wire change":     # the right length, but another mask for a part of it
        j = r.randrange(0, len(good), 2)
        a = r.randint(250, good[j][1] - 550)
        bad = good[:j] + [(good[j][0], a), (r.choice((good[j][0] ^ 3, 3, good[j][0] | 4)), 280),
                          (good[j][0], good[j][1] - a - 280)] + good[j + 1:]
    elif kind == "no gap":
        j = r.randrange(1, len(good) - 1, 2)
        while good[j - 1][0] == good[j + 1][0]:     # the last gap stands between A or B and B
            good[j - 1] = (3 - good[j - 1][0], good[j - 1][1])
        bad = good[:j] + good[j + 1:]
    elif kind == "34 bytes":
        bad = timed(frame([r.randrange(256) for _ in range(r.choice((34, 35, 67, 98)))]), pick)
    elif kind == "one byte":
        bad = timed(frame([r.choice((0, r.randrange(256)))]), pick)
    elif kind == "no byte":
        bad = [good[0], good[1], good[-1]]
    elif kind == "seal alone":
        bad = [good[-1]]
    elif kind == "long low":
        bad = good[:i // 2 * 2] + [(r.choice((1, 2)), r.choice((60_000, 120_000)))]
    elif kind == "more after the seal":     # the seal of a bad frame closes it
        bad = good[:2] + good[4:] + [(0, 5000)] + good
    elif kind == "too early":       # a good frame after 49.9 us of idle is still the old turn
        first = r.choice((good[:1], [(1, 8700)], [(1, 1100)], good[:r.randrange(1, len(good) - 1, 2)], good[:2] + good[4:],
                          [(2, 1100)], [(3, 1100)], [(1, 300), (2, 300)], [(1, 9200)], good[:3] + [(3 - good[2][0], 300)]))
        bad = first + [(0, 49_900)] + good
    assert read(bad) is None and all(a[0] != b[0] for a, b in zip(bad, bad[1:])), kind
    return bad


DAMAGE = ("check leader short gap pulse seal".split() + "leader on B/group missing/seal on A/both wires/C or D/"
          "wire change/no gap/34 bytes/one byte/no byte/seal alone/long low/more after the seal/too early".split("/"))


def forty(seed, mode):
    """Like the announced test: all lengths, 12 damaged requests among 40."""
    r = random.Random(seed)
    pick = picker(mode, r)
    bad = set(r.sample([i for i in range(40) if i not in (0, 1, 3, 5, 12, 39)], 12))
    requests = []
    for i in range(40):
        if i in bad:
            requests.append(damaged(r, pick))
            continue
        n = {0: 2, 1: 1, 3: 32, 5: 31, 12: 16}.get(i) or r.randint(1, 9)
        x = [0x35, 0xCA] if i == 0 else [r.randrange(256) for _ in range(n)]
        requests.append(timed(frame(pack(x)), pick))
    return requests


def every_damage(seed):
    """Every kind of damage, each followed by a good message."""
    r = random.Random(seed)
    requests = []
    for kind in DAMAGE:
        for _ in range(2):
            requests.append(damaged(r, r.randint, kind))
            requests.append(timed(frame(pack([r.randrange(256) for _ in range(r.randint(1, 4))])), r.randint))
    return requests


def every_length(seed, mode="min"):
    r = random.Random(seed)
    values = (lambda: r.randrange(256), lambda: 255, lambda: 0, lambda: r.choice((0xAA, 0x22, 0x82, 0xEA)))
    return [timed(frame(pack([values[(n + seed) % 4]() for _ in range(n)])), picker(mode, r)) for n in range(1, 33)]


def fastest(seed):
    """The longest messages with the bytes that leave the least time."""
    r = random.Random(seed)
    few = [b for b in range(128, 256) if sum(b >> i & 1 for i in (0, 2, 4, 6)) <= 1]
    return [timed(frame(pack([r.choice(some) for _ in range(n)])), min)
            for n in (32, 31) for some in (few, [0xEA], [0xBA, 0xEA], [0, 2, 8, 10], [0xEE, 0xAA])]


def every_limit(seed):
    """One run at a time on its limit (good) and 100 ns outside (bad)."""
    r = random.Random(seed)
    requests = []
    for where in ("leader", "first gap", "gap", "last gap", "one", "two", "seal"):
        runs = frame(pack([0x1E, 0xB4]))
        place = {"leader": [0], "first gap": [1], "seal": [len(runs) - 1], "last gap": [len(runs) - 2],
                 "gap": range(3, len(runs) - 2, 2), "one": [i for i, v in enumerate(runs) if v[1] == 1 and v[0]],
                 "two": [i for i, v in enumerate(runs) if v[1] == 2]}[where]
        for off in (-100, 0, SLACK, SLACK + 100):
            for mode in ("min", "max"):
                bad = timed(runs, picker(mode, r))
                i = r.choice(place)
                bad[i] = (runs[i][0], runs[i][1] * UNIT + off)
                requests.append(bad)
    return requests


def test_the_example():
    x = [0x35, 0xCA]
    assert pack(x) == [0x35, 0x93, 0xCA] and pack(operate(x)) == [0x35, 0x90, 0xC9]
    assert sum(ns for _, ns in timed(frame(pack(x)), min)) == 106_100 - 50_000
    assert sum(ns for _, ns in timed(frame(pack(operate(x)), 1), min)) == 175_300 - 118_100
    assert run([timed(frame(pack(x)), min)]) is None


def test_forty():
    assert run(forty(1, "vary"), phase=7) is None


def test_every_damage():
    assert run(every_damage(1), phase=14) is None


def test_every_limit():
    assert run(every_limit(1), phase=20) is None


def test_every_length():
    assert run(every_length(1)) is None


def test_the_fastest():
    assert run(fastest(1), phase=3) is None


def test_long_pauses():
    r = random.Random(3)
    assert run(forty(3, "vary")[:12], 11, lambda: r.choice((QUIET, QUIET + 7, 1_999_999, 2_100_000, 5_000_001))) is None


def test_ignored_input():
    """Traffic between a good request and its answer changes nothing."""
    x = [1, 2, 3]
    good = timed(frame(pack(x)), min)
    for extra in ([(0, 400), (1, 1100)], [(0, 5000), (2, 1100)], [(0, 1100), (3, 300), (1, 9000)]):
        trace, _ = play(Requester([good + extra, good]), CANDIDATE, "ABCD")
        level, last, spans = 0, None, []
        for now, changes in trace:
            if last is not None:
                spans.append((level, now - last))
            for wire, value in changes.items():
                level = level & ~(1 << "ABCD".index(wire)) if value else level | 1 << "ABCD".index(wire)
            last = now
        begin = [i for i, (mask, ns) in enumerate(spans) if not mask and ns >= QUIET]
        assert len(begin) == 1
        for part, sent in ((spans[:begin[0]], good + extra), (spans[begin[0] + 1:], good)):
            assert part[:len(sent)] == sent
            answer = [(mask >> 2, ns) for mask, ns in part[len(sent) + 1:]]
            assert read(answer, 1) == operate(x)
            assert 12_000 <= sum(ns for _, ns in part[len(good):len(sent) + 1]) <= 30_000


def suite(jobs):
    work = []
    for i, phase in enumerate((0, 7, 14, 20, 3, 11)):
        for mode in ("vary", "min", "max"):
            work.append(("forty %s, seed %d" % (mode, 100 + i), forty(100 + i, mode), phase))
        work.append(("every damage, seed %d" % i, every_damage(i), phase))
        work.append(("every limit, seed %d" % i, every_limit(i), phase))
        work.append(("fastest, seed %d" % i, fastest(i), phase))
        work.append(("every length, seed %d" % i, every_length(i, ("min", "max", "vary")[i % 3]), phase))
    delays, failed = [], 0

    def one(item):
        name, requests, phase = item
        r = random.Random(name)
        pause = (lambda: QUIET) if phase % 2 == 0 else lambda: QUIET + r.choice((0, r.randrange(100), r.randrange(100_000)))
        return name, phase, len(requests), run(requests, phase, pause, delays)
    with ThreadPoolExecutor(jobs) as pool:
        for name, phase, count, wrong in pool.map(one, work):
            failed += wrong is not None
            print("%-28s phase %2d  %3d requests  %s" % (name, phase, count, wrong or "pass"), flush=True)
    print("answers begin %d to %d ns after the request" % (min(delays)[0], max(delays)[0]))
    return failed


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--mode", choices=("vary", "min", "max"), default="vary")
    parser.add_argument("--phase", type=int, default=0)
    parser.add_argument("--suite", action="store_true")
    parser.add_argument("--jobs", type=int, default=os.cpu_count())
    a = parser.parse_args()
    if a.suite:
        sys.exit(bool(suite(a.jobs)))
    result = run(forty(a.seed, a.mode), a.phase)
    print(result or "pass")
    sys.exit(result is not None)
