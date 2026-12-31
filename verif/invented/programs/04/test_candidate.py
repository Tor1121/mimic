"""Dewpath: a requester and a judge written from the sheet alone.

    python3 test_candidate.py [--repo DIR] [--phase NS]... [NAME]...

DIR is the unpacked repository (else MIMIC_REPO, or a directory `mimic` nearby).
Without a NAME every test runs. With INVENTED_VERILOG=1 (after `make -C verif/replay`)
each run also compares the chip's Verilog on every clock. pytest runs this file as well.

The requester sends a list of cases. A case is a list of runs (low?, ns), the pause before it and
the answer it must get, or None for silence. The judge sees only the wire. It knows which edges the requester
made, takes the others as the chip's, and holds every one of them against the sheet.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import os
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
QUIET = 50_000
SPREAD = 300


# ------------------------------------------------------------------ the sheet
def check_byte(x):
    return (sum(x) ^ 167) % 256


def operation(x):
    return [16 * (a % 16) + a // 16 for a in x]


def units(coded, d):
    """The runs of a frame as (low?, k)."""
    runs = [(1, 9 if d else 8), (0, 3)]
    for b in coded:
        for i in range(4):
            v = b >> 2 * i & 3
            runs += [(1, 1 + (v & 1)), (0, 1 + (v >> 1))]
    return runs + [(1, 12)]


def timed(runs, pick):
    return [(low, k * 1100 + pick(0, SPREAD)) for low, k in runs]


def frame(x, pick, d=0):
    return timed(units([*x, check_byte(x)], d), pick)


def read(spans, d):
    """The payload of a frame of (low?, ns), or None if it breaks any rule."""
    runs = []
    for low, ns in spans:
        k = ns // 1100
        if not k * 1100 <= ns <= k * 1100 + SPREAD:
            return None
        runs.append((low, k))
    body = runs[2:-1]
    if runs[:2] != [(1, 9 if d else 8), (0, 3)] or runs[-1] != (1, 12) or len(body) % 8:
        return None
    if any(low != 1 - i % 2 or k not in (1, 2) for i, (low, k) in enumerate(body)):
        return None
    bits = [k - 1 for _, k in body]
    coded = [sum(bit << i for i, bit in enumerate(bits[j:j + 8])) for j in range(0, len(bits), 8)]
    if not 2 <= len(coded) <= 33 or coded[-1] != check_byte(coded[:-1]):
        return None
    return coded[:-1]


# -------------------------------------------------------------- the requester
class Requester:
    """Starts each case when its pause has passed since the last edge of anybody."""

    def __init__(self, cases):
        self.cases = list(cases)
        self.sent = []              # (start, end) of each case
        self.mine = set()           # times of its own edges
        self.edges = []
        self.low = 0
        self.start = self.cases[0][1]

    def step(self, now, changes, wake):
        drive = {}
        if wake and not self.edges and self.start == now:
            spans = self.cases[len(self.sent)][0]
            at, self.edges = now, []
            for low, ns in spans:
                self.edges.append((at, low))
                at += ns
            self.edges.append((at, 0))
            self.sent.append((now, at))
            self.start = None
        if wake and self.edges and self.edges[0][0] == now:
            _, low = self.edges.pop(0)
            if low != self.low:
                self.low = low
                self.mine.add(now)
                drive = {"A": 0 if low else None}
        if changes and not self.edges:
            more = len(self.sent) < len(self.cases)
            self.start = now + self.cases[len(self.sent)][1] if more and changes["A"] else None
        return drive, self.edges[0][0] if self.edges else self.start


def judge(cases, requester, trace):
    """Every error as a line of text."""
    wrong = []
    if len(requester.sent) != len(cases):
        wrong.append(f"only {len(requester.sent)} of {len(cases)} cases were sent")
    starts = [s for s, _ in requester.sent[1:]] + [float("inf")]
    for i, ((spans, _, y), (start, end), until) in enumerate(zip(cases, requester.sent, starts)):
        theirs = [(t, c["A"]) for t, c in trace if start <= t < until and t not in requester.mine]
        if y is None:
            if theirs:
                wrong.append(f"case {i}: {len(theirs)} edges instead of silence")
            continue
        if not theirs:
            wrong.append(f"case {i}: no answer")
            continue
        delay = theirs[0][0] - end
        if not 12_000 <= delay <= 30_000:
            wrong.append(f"case {i}: the answer starts after {delay} ns")
        if len(theirs) % 2 or any(level != j % 2 for j, (_, level) in enumerate(theirs)):
            wrong.append(f"case {i}: the levels do not alternate")
            continue
        got = read([(1 - j % 2, b[0] - a[0]) for j, (a, b) in enumerate(zip(theirs, theirs[1:]))], 1)
        if got != y:
            wrong.append(f"case {i}: answer {got} instead of {y}")
    return wrong


# ------------------------------------------------------------------ the cases
def good(x, pick, pause=QUIET):
    return frame(x, pick), pause, operation(x)


def bad(spans, pause=QUIET):
    assert read(spans, 0) is None
    return spans, pause, None


def picker(seed, mode):
    return {"min": min, "max": max, "vary": random.Random(seed).randint}[mode]


def changed(spans, i, ns):
    return spans[:i] + [(spans[i][0], ns)] + spans[i + 1:]


def cut(spans, runs):
    """The message breaks off after so many runs, the last one a low."""
    return spans[:runs if runs % 2 else runs - 1]


def forty(seed, mode):
    """Like the hidden test: 40 requests, 12 of them damaged in four ways."""
    r, pick = random.Random(seed), picker(seed + 1, mode)
    damaged = r.sample([i for i in range(1, 40) if i not in (3, 9, 20)], 12)
    for i in range(40):
        n = {0: 1, 3: 32, 9: 32, 20: 31}.get(i) or r.randint(1, 8)
        x = [r.randrange(256) for _ in range(n)]
        spans = frame(x, pick)
        if i not in damaged:
            yield spans, QUIET, operation(x)
            continue
        kind = damaged.index(i) % 4
        if kind == 0:
            yield bad(timed(units([*x, check_byte(x) ^ 1 << r.randrange(8)], 0), pick))
        elif kind == 1:
            yield bad(changed(spans, 0, r.choice((4, 7, 9, 10, 12)) * 1100 + pick(0, SPREAD)))
        elif kind == 2:
            yield bad(cut(spans, r.randrange(3, len(spans) - 1)))
        else:
            yield bad(changed(spans, r.randrange(len(spans) - 1), r.choice((700, 1800, 2900, 4000))))


def lengths(seed, mode):
    """Every number of coded bytes from 0 to 36, then the extreme bytes at full length."""
    r, pick = random.Random(seed), picker(seed, mode)
    yield bad(timed(units([], 0), pick))
    for n in range(36):
        x = [r.randrange(256) for _ in range(n)]
        yield good(x, pick) if 1 <= n <= 32 else bad(frame(x, pick))
    for b in (0, 255, 0x0F, 0xF0):
        yield good([b] * 32, pick)
    yield bad(frame([7] * 70, pick))
    yield good([1], pick)


def single_bytes(seed, mode):
    """Every byte, and with it every check, then every check that is wrong by one bit."""
    pick = picker(seed, mode)
    for b in range(256):
        yield good([b], pick)
    for bit in range(8):
        yield bad(timed(units([0x5A, check_byte([0x5A]) ^ 1 << bit], 0), pick))
        yield good([bit], pick)


def limits(seed, mode):
    """Each kind of run at both limits, and 100 ns outside. After each damage a good message."""
    r, pick = random.Random(seed), picker(seed, mode)
    x = [0x35, 0xCA]
    spans = frame(x, pick)
    last = len(spans) - 1
    for i in (0, 1, 2, 3, 4, 5, 10, last - 9, last - 8, last - 1, last):
        k = spans[i][1] // 1100
        for ns in (k * 1100, k * 1100 + SPREAD):
            yield changed(spans, i, ns), QUIET, operation(x)
        for ns in (k * 1100 - 100, k * 1100 + SPREAD + 100):
            yield bad(changed(spans, i, ns))
            y = [r.randrange(256)]
            yield frame(y, min), QUIET, operation(y)


def other_units(seed, mode):
    """Runs of a whole number of units, but not of the right one."""
    pick = picker(seed, mode)
    x = [0x35, 0xCA]
    spans = frame(x, pick)
    last = len(spans) - 1
    for i in (*range(10), last - 1, last):
        for k in (*range(1, 14), 14 + i % 2, 16, 17, 18, 19 + i % 2):
            new = changed(spans, i, k * 1100 + pick(0, SPREAD))
            if read(new, 0) is None:
                yield bad(new)
                yield good([k], pick)


def wrong_run(seed, mode):
    """One run of no legal length, at every place. Then the message goes on to its proper end."""
    r, pick = random.Random(seed), picker(seed, mode)
    spans = frame([0x35, 0xCA], pick)
    for i in range(len(spans)):
        for ns in (300, 700, 1800, 2900):
            yield bad(changed(spans, i, ns))
            yield good([r.randrange(256)], pick)


def broken(seed, mode):
    """The message ends after any run. The next one comes at the earliest time."""
    pick = picker(seed, mode)
    spans = frame([0x35, 0xCA], pick)
    for runs in range(1, len(spans), 2):
        yield bad(cut(spans, runs))
        yield good([runs, 255 - runs], pick)
    # broken off with a long low, also with one so long that nothing counts it
    for ns in (20_000, 45_000, 60_000, 300_000):
        yield bad(changed(spans[:5], 4, ns))
        yield good([1, 2, 3], pick)
        yield bad([(1, ns)])
        yield good([4, 5], pick)


def late_ends(seed, mode):
    """Lows that end just outside a limit or are spikes, then the shortest pause and a leader at a limit."""
    pick = picker(seed, mode)
    spans = frame([0x35, 0xCA], pick)
    for ns in (250, 270, 292, 313, 333, 354, 417, 1000, 1500, 2100, 2600, 13_100, 13_600, 13_620, 13_640, 22_917):
        for at in (4, len(spans) - 1):
            if at == 4 or ns > 13_000:
                broken_off = changed(spans[:at + 1], at, ns)
                yield bad(broken_off)
                yield frame([ns % 256], min), QUIET, operation([ns % 256])
                yield bad(broken_off)
                yield bad(changed(frame([1], min), 0, 9200))
                yield bad(broken_off)
                yield bad(changed(frame([1], min), 0, 8700))
                yield bad(broken_off)
                yield frame([2], max), QUIET, operation([2])


def power_up(seed, mode):
    """50 us have to pass after power-up as well."""
    pick = picker(seed, mode)
    yield frame([1, 2], pick), QUIET - 100, None
    yield good([3], pick)


def spikes(seed, mode):
    """An edge pair 250 ns apart in the middle of a run, and at its start."""
    pick = picker(seed, mode)
    x = [0x9C, 0x63]
    spans = frame(x, pick)
    for i in (0, 1, 2, 3, 8, 9, len(spans) - 2, len(spans) - 1):
        low, ns = spans[i]
        for before in (250, 400, ns // 2, ns - 550):
            if before >= 250 and ns - before - 250 >= 250:
                part = [(low, before), (1 - low, 250), (low, ns - before - 250)]
                yield bad(spans[:i] + part + spans[i + 1:])
                yield good([i, before % 256], pick)


def pauses(seed, mode):
    """Only 50 us of high make the chip ready again."""
    pick = picker(seed, mode)
    x, y = [0x11, 0x22, 0x43], [0x77]
    wrong = timed(units([*x, check_byte(x) ^ 4], 0), pick)
    for pause in (QUIET, QUIET + 7, QUIET + 100, 50_333, 77_777, 1_000_000, 2_500_000):
        yield bad(wrong, pause)
        yield good(x, pick, pause)
    for gap in (3300, 12_000, 30_000, 45_000, 49_800, 49_900):
        # whatever follows a closed or broken message within less than 50 us is no message
        for first in (wrong, cut(wrong, 6), cut(wrong, 11), changed(wrong, len(wrong) - 1, 13_600), wrong[:1]):
            yield bad(first + [(0, gap)] + frame(y, pick))
            yield good(y, pick)
        # and the pause counts from the last edge
        yield bad(wrong + [(0, gap), (1, 250), (0, gap), (1, 1200)])
        yield good(x, pick)
    # 20 us between two messages: the lengths are those of a gap no message has
    yield bad(cut(wrong, 6) + [(1, 19_900), (0, 19_900)] + frame(y, pick))
    yield good(y, pick)
    # an answer is no request
    yield bad(frame(x, pick, 1))
    yield good(x, pick)


def example(seed, mode):
    """The worked exchange of the sheet, to the nanosecond for the request."""
    yield good([0x35, 0xCA], min)


TESTS = dict(example=example, forty=forty, lengths=lengths, single_bytes=single_bytes, limits=limits,
             other_units=other_units, wrong_run=wrong_run, broken=broken, late_ends=late_ends, power_up=power_up, spikes=spikes, pauses=pauses)


# -------------------------------------------------------------------- running
def repository(given=None):
    places = [given, os.environ.get("MIMIC_REPO"), HERE / "mimic", HERE.parent / "mimic", Path.cwd(), Path.cwd() / "mimic"]
    for place in filter(None, places):
        if (Path(place) / "verif" / "invented" / "play.py").is_file():
            return Path(place).resolve()
    raise SystemExit("the repository was not found: use --repo or MIMIC_REPO")


def run(name, seed, mode, phase, repo=None):
    path = str(repository(repo) / "verif" / "invented")
    if path not in sys.path:
        sys.path.insert(0, path)
    from play import play
    cases = list(TESTS[name](seed, mode))
    requester = Requester(cases)
    trace, _ = play(requester, HERE / "candidate.py", "A", phase=phase, limit=200_000_000)
    wrong = judge(cases, requester, trace)
    delays = []
    for (_, _, y), (_, end) in zip(cases, requester.sent):
        if y is not None:
            delays += [t - end for t, _ in trace if t > end][:1]
    return name, seed, mode, phase, len(cases), wrong, (min(delays), max(delays)) if delays else None


def plan(names, phases, full=False):
    """`forty` runs in every mode at every phase, the others in one mode at each phase, the long ones once in each mode."""
    modes = ("vary", "min", "max")
    for name in names:
        jobs = [(p, m) for p in phases for m in range(3)]
        if name in ("example", "power_up"):
            jobs = [(p, 0) for p in phases]
        elif name in ("lengths", "single_bytes", "other_units", "wrong_run", "spikes") and not full:
            jobs = [(phases[m % len(phases)], m) for m in range(3)]
        elif name != "forty" and not full:
            jobs = [(p, i % 3) for i, p in enumerate(phases)]
        for phase, m in jobs:
            yield name, 100 * phase + m, modes[m], phase


def test_sheet():
    """The rules above against the worked exchange."""
    assert [*operation([0x35, 0xCA]), check_byte([0x53, 0xAC])] == [0x53, 0xAC, 0x58]
    assert sum(ns for _, ns in frame([0x35, 0xCA], min)) == 113_800 - 50_000
    assert sum(ns for _, ns in frame([0x53, 0xAC], min, 1)) == 190_700 - 125_800


def test_candidate():
    for job in plan(("example", "forty", "limits", "broken"), (7,)):
        assert not run(*job)[5]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("names", nargs="*", metavar="NAME", help=", ".join(TESTS))
    parser.add_argument("--repo")
    parser.add_argument("--phase", type=int, action="append")
    parser.add_argument("--full", action="store_true", help="every test in every mode at every phase")
    parser.add_argument("--jobs", type=int, default=os.cpu_count())
    a = parser.parse_args()
    test_sheet()
    jobs = list(plan(a.names or TESTS, a.phase or (0, 7, 14, 20), a.full))
    failed = 0
    with ProcessPoolExecutor(a.jobs) as pool:
        for result in [pool.submit(run, *job, a.repo) for job in jobs]:
            name, seed, mode, phase, count, wrong, delays = result.result()
            failed += bool(wrong)
            print("FAIL" if wrong else "PASS", name, "seed", seed, mode, "phase", phase, "%d cases" % count,
                  "answers after %d to %d ns" % delays if delays else "", *wrong[:5], sep="  ", flush=True)
    print("%d of %d runs failed" % (failed, len(jobs)))
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())
