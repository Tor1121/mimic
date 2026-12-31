"""Tests of candidate.py against a requester and a judge written from the sheet of Starling.

    python3 test_candidate.py [--repo DIR] [--jobs N] [--verilog] [GROUP ...]

GROUP is one or more of
    example    the worked exchange of the sheet
    runs       40 requests as the brief describes them, shortest, longest and varying times
    edges      every limit of every kind of run, exact and 100 ns outside
    damage     every kind of damage, each followed by a good message
    early      too short and just long enough: the pause after power-up and after an answer
    lengths    1 to 32 bytes, half of all first bytes, the slowest sums
Without a group all of them run. DIR is the unpacked repository (default: $MIMIC, else ./mimic,
../mimic and so on upwards). --verilog runs the chip's Verilog beside the model (build it first
with `make -C verif/replay`).

The judge sees the wire and knows which edges the requester made. It decides from the requester's
edges alone, by the sheet, which frames are valid, and takes every other edge for the device's.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import os
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
IDLE = 50_000
SEAL = (13_200, 13_500)
TURN = (12_000, 30_000)


# ---------------------------------------------------------------- the sheet
def band(k):
    return k * 1100, k * 1100 + 300


def coded(x):
    return [(sum(x) + 17 * len(x)) % 256] + list(x)


def answer_to(x):
    return [(a + x[0]) % 256 for a in x]


def units(data, d, bits=None):
    """The frame as [low, units]. `bits` cuts or lengthens the body to that many bits."""
    body = [b >> i & 1 for b in data for i in range(8)]
    if bits is not None:
        body = (body + [0] * 8)[:bits]
    runs = [[1, 8 + d], [0, 1]]
    for v in body:
        runs += [[1, 1], [0, 1 + v], [1, 2 - v], [0, 3]]
    return runs + [[1, 12]]


def frame(data, pick, d=0, bits=None):
    return [[low, pick(*band(k))] for low, k in units(data, d, bits)]


def fits(run, low, k):
    return run[0] == low and band(k)[0] <= run[1] <= band(k)[1]


def decode(runs, d):
    """The payload, or None. `runs` ends with the low that closed the reception."""
    if len(runs) < 3 or not (fits(runs[0], 1, 8 + d) and fits(runs[1], 0, 1) and fits(runs[-1], 1, 12)):
        return None
    body, data = runs[2:-1], []
    if len(body) % 32 or not 2 <= len(body) // 32 <= 33:
        return None
    for i in range(0, len(body), 4):
        v = next((v for v in (0, 1) if fits(body[i], 1, 1) and fits(body[i + 1], 0, 1 + v)
                  and fits(body[i + 2], 1, 2 - v) and fits(body[i + 3], 0, 3)), None)
        if v is None:
            return None
        data.append(v)
    data = [sum(data[i + j] << j for j in range(8)) for i in range(0, len(data), 8)]
    return data[1:] if coded(data[1:]) == data else None


# ---------------------------------------------------------------- the two sides of the wire
class Requester:
    """Sends the cases one after the other: (runs, pause before it after the last edge)."""

    def __init__(self, cases):
        self.cases = list(cases)
        self.queue, self.made = [], []
        self.index, self.low = 0, 0
        self.alarm = None

    def step(self, now, changes, wake):
        drive = {}
        if wake and self.alarm == now:
            if not self.queue:
                t = now
                for low, length in self.cases[self.index][0]:
                    self.queue.append((t, low))
                    t += length
                self.queue.append((t, 0))
                self.index += 1
            _, low = self.queue.pop(0)
            assert low != self.low, "two runs of one level"
            self.low = low
            self.made.append((now, low))
            drive = {"A": 0 if low else None}
            self.alarm = self.queue[0][0] if self.queue else None
        if (changes or now == 0) and not self.queue:        # wait again after every edge
            high = changes.get("A", 1)
            more = self.index < len(self.cases)
            self.alarm = now + self.cases[self.index][1] if high and more else None
        return drive, self.alarm


def judge(trace, end, made):
    """Returns the delays and lengths of the answers. Raises AssertionError."""
    edges = [(t, 1 - c["A"]) for t, c in trace]
    mine = set(made)
    assert mine <= set(edges), "the device drove the wire while the requester did"
    theirs = [e for e in edges if e not in mine]
    for (a, _), (b, _) in zip(edges, edges[1:]):
        assert b - a >= 250, "two edges within 250 ns at %d" % b
    delays, last, runs, closed, waiting = [], 0, [], True, list(theirs)
    # Only an idle time lets a frame begin. `last` is the last edge of either side.
    for i, (t, low) in enumerate(edges):
        if (t, low) not in mine:
            last = t
            continue
        if low and t - last >= IDLE:
            runs, closed = [], False
        elif not closed:
            runs.append([1 - low, t - last])
            if not low and SEAL[0] <= runs[-1][1] <= SEAL[1]:
                closed = True
                x = decode(runs, 0)
                if x is not None:
                    reply = [e for e in waiting if e[0] > t]
                    n = 2 + 32 * (len(x) + 1) + 2
                    reply, waiting = reply[:n], reply[n:]
                    assert len(reply) == n, "no whole answer to the request that ended at %d" % t
                    spans = [[a[1], b[0] - a[0]] for a, b in zip(reply, reply[1:])]
                    delay = reply[0][0] - t
                    assert TURN[0] <= delay <= TURN[1], "answer after %d ns" % delay
                    got = decode(spans, 1)
                    assert got is not None, "a bad frame as answer to %s at %d: %s" % (x, t, spans)
                    assert got == answer_to(x), "wrong answer to %s: %s" % (x, got)
                    delays.append((delay, len(x)))
        last = t
    answers = sum(2 + 32 * (n + 1) + 2 for _, n in delays)
    assert len(theirs) == answers, "the device sent %d edges, %d belong to answers" % (len(theirs), answers)
    assert not edges or not edges[-1][1], "the wire stays low"
    return delays


# ---------------------------------------------------------------- the cases
def shortest(a, b):
    return a


def longest(a, b):
    return b


def good(r, pick, n=None, x=None):
    x = x or [r.randrange(256) for _ in range(n or r.randint(1, 5))]
    return frame(coded(x), pick)


def example():
    return [(frame([0x46, 0x35], shortest), IDLE)], 1


def runs(seed, mode):
    """40 requests, 12 of them damaged: the mixture that the brief describes."""
    r = random.Random(seed)
    pick = {"min": shortest, "max": longest, "vary": r.randint}[mode]
    lengths = [1, 2, 32, 3, 8, 16, 31, 1] + [r.randint(1, 7) for _ in range(32)]
    r.shuffle(lengths)
    bad = r.sample(range(39), 12)
    cases = []
    for i, n in enumerate(lengths):
        x = [r.randrange(256) for _ in range(n)]
        data = coded(x)
        f = frame(data, pick)
        if i in bad:
            kind = bad.index(i) % 4
            if kind == 0:
                data[0] ^= 1 << r.randrange(8)
                f = frame(data, pick)
            elif kind == 1:
                f[0][1] = r.choice([9900, 10200, 8700, 9200, 11300, 7000])
            elif kind == 2:                     # broken off after a low
                f = f[:2 * r.randrange(1, len(f) // 2) + 1]
            else:                               # a duration that does not exist
                f[r.randrange(1, len(f) - 1)][1] = r.choice([1000, 1500, 1800, 2100, 2600, 2900, 3200, 3700])
        cases.append((f, IDLE if mode != "vary" else IDLE + r.choice([0, r.randrange(30_000)])))
    return cases, 28


def edges(seed, part):
    """Every place of a frame, with each limit of its run and each value 100 ns outside."""
    r = random.Random(seed)
    cases, count = [], 0
    data = coded([0xA6])
    places = list(range(0, 18)) + list(range(30, 42)) + [62, 63, 64, 65, 66]
    for place in places[part::4]:
        low, k = units(data, 0)[place]
        lo, hi = band(k)
        for length in (lo, hi, lo - 100, hi + 100):
            f = frame(data, r.randint)
            f[place][1] = length
            count += lo <= length <= hi
            cases.append((f, IDLE))
    return cases, count


def damage(seed, part):
    r = random.Random(seed)
    pick = r.randint
    cases = []
    count = 0

    def bad(f, pause=IDLE, after=IDLE):
        cases.append((f, pause))
        ok(after)

    def ok(pause=IDLE):
        nonlocal count
        cases.append((good(r, pick, r.randint(1, 2)), pause))
        count += 1

    two = coded([0x35, 0xC1])
    if part == 0:                               # the leader
        for length in (300, 1100, 1400, 2200, 3300, 6700, 8700, 9200, 9900, 10_200, 13_200, 13_500, 20_000, 120_000):
            f = frame(two, pick)
            f[0][1] = length
            bad(f)
        bad([[1, 8800]])                        # nothing but a leader
        bad([[1, 6700]])
        bad([[1, 13_300]])
        bad([[1, 300]])
        bad([[1, 300], [0, 300], [1, 9000]])
    elif part == 1:                             # broken off everywhere in the first bytes
        whole = frame(two, pick)
        for cut in list(range(1, 36, 2)) + [65, 97]:
            f = [list(run) for run in whole[:cut]]
            if r.random() < 0.5:                # let go in the middle of a low
                f[-1][1] = r.randrange(300, 1000)
            bad(f)
    elif part == 2:                             # the seal
        for length in (300, 1100, 2300, 9000, 12_000, 13_100, 13_600, 20_000, 60_000):
            f = frame(two, pick)
            f[-1][1] = length
            bad(f)
        for bits in (0, 1, 2, 4, 7, 8, 9, 12, 15, 17, 23, 25):    # a body of so many bits
            bad(frame(two, pick, bits=bits))
            bad(frame(coded([0xFF, 0xFF]), pick, bits=bits))
        for place in (4, 34, 36):               # a seal where another low belongs
            f = frame(two, pick)[:place + 1]
            f[-1][1] = pick(*SEAL)
            bad(f)
    elif part == 3:                             # the time between frames
        cut = frame(two, pick)[:21]
        whole = frame(coded([7, 200, 9]), pick)
        for pause in (12_000, 20_000, 31_000, 40_000, 49_000, 49_900):  # too short: still the same turn
            for first in (cut, [[1, 8900]], [[1, 6000]], [[1, 13_300]], [[1, 300]]):
                bad(first)
                cases.insert(-1, (whole, pause))
        f = frame([two[0] ^ 1] + two[1:], pick)     # closed by its seal, and then a good frame
        bad(f + [[0, 15_000]] + whole)
        f = frame(coded([7]), pick)
        f[0][1] = 8700
        bad(f + [[0, 3400]] + whole)
        for first in (cut, [[1, 8900]], [[1, 6000]], [[1, 13_300]], [[1, 300]], [[1, 70_000]]):
            for pause in (50_000, 50_001, 50_020, 50_100, 75_000):
                bad(first, after=pause)
    else:                                       # the check, the order of the runs, glitches
        for bit in range(8):
            f = coded([r.randrange(256) for _ in range(3)])
            f[r.randrange(4)] ^= 1 << bit
            bad(frame(f, pick))
        for place in (3, 4, 5, 35, 36, 37, 64, 65, 66, 67):
            for k in (1, 2, 3, 4):
                f = frame(two, pick)
                if units(two, 0)[place][1] != k:
                    f[place][1] = pick(*band(k))
                    bad(f)
        for place in (0, 1, 2, 3, 4, 5, len(units(two, 0)) - 1):    # a pulse of 260 ns inside a run
            f = frame(two, pick)
            low, length = f[place]
            at = r.randrange(260, length - 520)
            bad(f[:place] + [[low, at], [1 - low, 260], [low, length - at - 260]] + f[place + 1:])
        f = frame(two, pick)                    # a pulse at the start of the seal
        bad(f[:-1] + [[1, 1500], [0, 300], [1, 13_300]])
        bad(f[:-1] + [[1, 3000], [0, 1200], [1, 13_300]])
        for n in (0, 33, 34, 40):               # no payload, and too much
            bad(frame(coded([1] * n), shortest))
    return cases, count


def lengths(seed, part):
    r = random.Random(seed)
    pick = (shortest, longest, r.randint, shortest)[part]
    cases = []
    if part < 2:
        for n in range(1, 33):
            cases.append((good(r, pick, n), IDLE))
    elif part == 2:
        for a in range(0, 256, 2):
            cases.append((good(r, pick, x=[a, r.randrange(256)][:1 + a // 2 % 2]), IDLE))
    else:                                       # sums that take machines 1 and 2 longest and shortest
        for x in ([255] * 32, [0] * 32, [255, 0] * 16, [1] + [254] * 31, [255], [0], [128] * 2, [0, 255], [255, 255],
                  [1, 254], [0] * 31 + [255], [17] * 17):
            cases.append((good(r, pick, x=list(x)), IDLE))
    return cases, len(cases)


def early(seed, pause):
    """The first request so long after power-up, then one so long after the answer to a good one."""
    r = random.Random(seed)
    f = [good(r, r.randint, 1) for _ in range(5)]
    return [(f[0], pause), (f[1], IDLE), (f[2], pause), (f[3], IDLE), (f[4], IDLE)], 5 if pause >= IDLE else 3


GROUPS = {
    "example": [("example", example, ())],
    "runs": [("runs %s %d" % (m, s), runs, (s, m)) for m, s in
             (("vary", 1), ("vary", 2), ("vary", 3), ("min", 4), ("max", 5))],
    "edges": [("edges part %d" % i, edges, (10 + i, i)) for i in range(4)],
    "damage": [("damage part %d" % i, damage, (20 + i, i)) for i in range(5)],
    "early": [("early %d" % t, early, (t, t)) for t in (30_000, 49_000, 49_900, 50_000, 50_010, 51_000)],
    "lengths": [("lengths part %d" % i, lengths, (30 + i, i)) for i in range(4)],
}


# ---------------------------------------------------------------- running them
def repository(given):
    places = [given, os.environ.get("MIMIC")] + [str(p / "mimic") for p in (HERE, *HERE.parents)]
    for place in places:
        if place and (Path(place) / "verif/invented/play.py").is_file():
            return Path(place).resolve()
    sys.exit("Where is the repository? Use --repo DIR.")


def one(job):
    repo, name, make, arguments, phase = job
    sys.path.insert(0, str(repo / "verif/invented"))
    from play import play
    cases, expected = make(*arguments)
    requester = Requester(cases)
    try:
        trace, end = play(requester, HERE / "candidate.py", "A", phase=phase, limit=10 ** 9)
        assert requester.index == len(cases), "only %d of %d cases were sent" % (requester.index, len(cases))
        delays = judge(trace, end, requester.made)
        assert len(delays) == expected, "%d answers, not %d" % (len(delays), expected)
        times = [d for d, _ in delays]
        return True, "%-18s phase %2d  pass  %3d frames, %3d answers after %d to %d ns" % (
            name, phase, len(cases), len(delays), min(times), max(times))
    except (AssertionError, RuntimeError) as error:
        return False, "%-18s phase %2d  FAIL  %s" % (name, phase, error)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("groups", nargs="*", metavar="GROUP")
    parser.add_argument("--repo")
    parser.add_argument("--jobs", type=int, default=os.cpu_count())
    parser.add_argument("--phase", type=int, nargs="*", default=[0, 7, 14, 20])
    parser.add_argument("--every-phase", action="store_true", help="each test at each phase, not one phase per test")
    parser.add_argument("--verilog", action="store_true")
    a = parser.parse_args()
    if unknown := set(a.groups) - set(GROUPS):
        parser.error("no such group: %s" % ", ".join(sorted(unknown)))
    if a.verilog:
        os.environ["INVENTED_VERILOG"] = "1"
    repo = repository(a.repo)
    tests = [t for g in a.groups or GROUPS for t in GROUPS[g]]
    jobs = []
    for i, (name, make, arguments) in enumerate(tests):
        for phase in a.phase if a.every_phase else [a.phase[i % len(a.phase)]]:
            jobs.append((repo, name, make, arguments, phase))
    failed = 0
    with ProcessPoolExecutor(a.jobs) as pool:
        for ok, line in pool.map(one, jobs):
            failed += not ok
            print(line, flush=True)
    print("%d of %d passed%s" % (len(jobs) - failed, len(jobs), ", with the Verilog" if a.verilog else ""))
    return int(failed > 0)


def test_the_worked_exchange_and_one_run():
    """For pytest: a short selection."""
    repo = repository(None)
    for name, make, arguments in GROUPS["example"] + GROUPS["runs"][:1]:
        ok, line = one((repo, name, make, arguments, 7))
        assert ok, line


if __name__ == "__main__":
    sys.exit(main())
