"""Harbor Mint: a requester and a judge written from the sheet alone, and the runs of candidate.py.

    python3 test_candidate.py                       the worked exchange and one run per mode
    python3 test_candidate.py SEED MODE PHASE [N]   one run of N (40) requests, MODE vary, min or max
    python3 -m pytest test_candidate.py             the same as the first line, and the sheet's own numbers

candidate.py lies beside this file. The repository is found through the environment variable MIMIC,
or in the directory of this file, above it, or in a directory `mimic` next to it. With
INVENTED_VERILOG=1 the Verilog runs as well (after `make -C verif/replay`).
"""
import os
from pathlib import Path
import random
import re
import sys

HERE = Path(__file__).resolve().parent
PLACES = [Path(os.environ["MIMIC"])] if os.environ.get("MIMIC") else [
    p / q for p in (Path.cwd(), HERE, *HERE.parents) for q in (".", "mimic")]
REPO = next((p for p in PLACES if (p / "verif/invented/play.py").is_file()), None)
if REPO is None:
    raise SystemExit("set MIMIC to the directory of the repository")
sys.path.insert(0, str(REPO / "verif/invented"))
from play import play  # noqa: E402

CANDIDATE = HERE / "candidate.py"
QUIET = 20000
KINDS = ("check unknown short timing early_late glitch split merge group closing empty overlong stuck leader_only "
         "tail").split()


# ---------------------------------------------------------------- the sheet
def check(x):
    return (sum(a * (a + 1) // 2 for a in x) + len(x)) % 256


def operation(s, x):
    return [(a + s + j) % 256 for j, a in enumerate(x)], (s + len(x)) % 256


def frame(coded, d, pick, leader=None):
    """Runs (is A low?, ns). `pick` chooses between two inclusive limits."""
    h = 8 + d
    length = leader or pick(650 * h, 691 * h - 1)
    u = length // h
    plan, p = [(0, 1)], 0
    for byte in coded:
        for shift in (6, 4, 2, 0):
            v = byte >> shift & 3
            plan += [(1, 1 + v), (0, 4 - v), (1, 1 + (v ^ p)), (0, 1)]
            p = v
    plan.append((1, 12))
    return [(1, length)] + [(low, pick(k * u, k * u + 150)) for low, k in plan]


def decode(runs, d):
    """The payload of a frame that keeps every rule, or None."""
    h = 8 + d
    if len(runs) < 3 or [low for low, _ in runs] != [1 - i % 2 for i in range(len(runs))]:
        return None
    if not 650 * h <= runs[0][1] <= 691 * h - 1:
        return None
    u = runs[0][1] // h
    ks = []
    for _, ns in runs[1:]:
        k = [k for k in (1, 2, 3, 4, 12) if k * u <= ns <= k * u + 150]
        if not k:
            return None
        ks.append(k[0])
    if ks[0] != 1 or ks[-1] != 12 or (len(ks) - 2) % 16:
        return None
    coded, p = [], 0
    for i in range(1, len(ks) - 1, 4):
        v = ks[i] - 1
        if v > 3 or ks[i + 1:i + 4] != [4 - v, 1 + (v ^ p), 1]:
            return None
        if i % 16 == 1:
            coded.append(0)
        coded[-1] = coded[-1] << 2 | v
        p = v
    if not 2 <= len(coded) <= 33 or check(coded[:-1]) != coded[-1]:
        return None
    return coded[:-1]


def closing(run):
    return run[0] == 1 and 7800 <= run[1] <= 8430


# ---------------------------------------------------------------- damage
def damaged(kind, x, r, pick):
    good = x + [check(x)]
    if kind == "check":
        good[r.randrange(len(good))] ^= 1 << r.randrange(8)
    if kind == "empty":
        good = r.choice([[], [0], [x[0]]])
    if kind == "overlong":
        x = [r.randrange(256) for _ in range(r.choice([33, 34, 37]))]
        good = x + [check(x)]
    runs = frame(good, 0, pick)
    u = runs[0][1] // 8
    body = range(1, len(runs) - 1)
    if kind == "unknown":                       # also with the rest of the frame in step with the new leader
        n = r.choice([5100, 5627, 3 * u, 5950, 6100, 10 * u, 12 * u, r.randint(1000, 5100), r.randint(5627, 7600)])
        runs = r.choice([[(1, n)] + runs[1:], frame(good, 0, pick, n)])
    elif kind == "short":
        n = r.randrange(3, len(runs), 2)
        runs = runs[:n]
    elif kind == "leader_only":
        runs = runs[:1]
    elif kind == "timing":                      # far from every band
        i = r.choice(body)
        runs[i] = runs[i][0], r.choice([1000, 1075, 1740, 2400, 3300, 4000])
    elif kind == "early_late":                  # the nearest damage the rules of the test allow
        i = r.choice(body)
        k = next(k for k in range(1, 5) if k * u <= runs[i][1] <= k * u + 150)
        runs[i] = runs[i][0], r.choice([k * u - 100, k * u + 250])
    elif kind == "glitch":
        i = r.choice(body)
        runs[i] = runs[i][0], r.randint(250, u - 100)
    elif kind == "split":                       # another level for 250 ns inside a run
        i = r.choice([i for i in range(len(runs)) if runs[i][1] >= 1300])
        low, ns = runs[i]
        a = r.randint(250, ns - 500)
        runs[i:i + 1] = [(low, a), (1 - low, 250), (low, ns - a - 250)]
    elif kind == "merge":                       # an edge pair is missing
        i = r.choice(body)
        runs[i - 1:i + 2] = [(runs[i - 1][0], sum(ns for _, ns in runs[i - 1:i + 2]))]
    elif kind == "group":                       # not whole bytes
        i = 2 + 4 * r.randrange((len(runs) - 3) // 4)
        del runs[i:i + 4 * r.randint(1, 3)]
        if (len(runs) - 3) % 16 == 0:
            runs[1:2] = runs[1:2] + runs[2:6]
    elif kind == "closing":
        runs[-1] = 1, r.choice([12 * u - 100, 12 * u + 250, 11 * u, 13 * u, 7700, 8530, 4000, 6000])
    elif kind == "stuck":
        runs[-1] = 1, r.randint(15000, 60000)
    elif kind == "tail":                        # a closed frame that is wrong, then a body without a leader
        runs[2] = 1, 1000
        runs += frame(good, 0, pick)[1:]
    return runs


# ---------------------------------------------------------------- the requester
class Requester:
    """Starts each request exactly 20000 ns after the last edge, whoever made it."""

    def __init__(self, seed, mode, count=40, kinds=KINDS):
        r = random.Random(seed)
        pick = {"min": min, "max": max, "vary": random.Random(seed ^ 0x5EED).randint}[mode]
        self.frames, self.names = [], []
        lengths = [1, 2, 32, 3, 4, 8, 16, 31, 5]
        for i in range(count):
            n = lengths[i // 2] if i % 2 == 0 and i // 2 < len(lengths) else r.randint(1, 7)
            x = [r.randrange(256) for _ in range(n)]
            if i == 0:
                x = [0x35]
            if i % 9 == 4:
                x = [r.choice([0, 255, 85, 170])] * n
            kind = kinds[(i // 2 + seed) % len(kinds)] if kinds and i % 2 else "good"   # damage, then a good one
            while True:
                runs = frame(x + [check(x)], 0, pick) if kind == "good" else damaged(kind, x, r, pick)
                if all(ns >= 250 for _, ns in runs):
                    break
            self.frames.append(runs)
            self.names.append(kind)
        self.todo = list(self.frames)
        self.edges, self.next = [], QUIET

    def step(self, now, changes, wake):
        drive = {}
        if wake and now == self.next:
            if not self.edges:
                t = now
                for low, ns in self.todo.pop(0):
                    self.edges.append((t, 0 if low else None))
                    t += ns
                self.edges.append((t, None))
            drive = {"A": self.edges.pop(0)[1]}
            self.next = self.edges[0][0] if self.edges else None
        if changes and not self.edges:
            self.next = now + QUIET if self.todo and changes["A"] else None
        return drive, self.next


# ---------------------------------------------------------------- the judge
def judge(trace, frames, names):
    """Looks at the wire alone. `frames` only says what was sent, to find the end of each request."""
    s, i, delays = 37, 0, []
    for number, (sent, name) in enumerate(zip(frames, names)):
        where = "request %d (%s): " % (number, name)
        start = trace[i][0]
        assert trace[i][1] == {"A": 0}, where + "it does not start low"
        t = start
        for j, (low, ns) in enumerate(sent):
            assert trace[i + j] == (t, {"A": 1 - low}), where + "the request was disturbed"
            t += ns
        i += len(sent)
        assert trace[i] == (t, {"A": 1}), where + "the request was disturbed at its end"
        i += 1
        first = next((j for j, run in enumerate(sent) if closing(run)), len(sent) - 1)
        x = decode(sent[:first + 1], 0)
        answer = []
        while i < len(trace) and trace[i][0] - trace[i - 1][0] < QUIET:
            answer.append(trace[i])
            i += 1
        if x is None:
            assert not answer, where + "an answer to a damaged request"
            continue
        assert name == "good" or name == "split", where + "the test itself: this is not damaged"
        y, s = operation(s, x)
        assert answer, where + "no answer"
        delay = answer[0][0] - t
        assert 4000 <= delay <= 12000, where + "the answer starts after %d ns" % delay
        delays.append(delay)
        runs = [(1 - a[1]["A"], b[0] - a[0]) for a, b in zip(answer, answer[1:])]
        assert answer[-1][1] == {"A": 1} and decode(runs, 1) == y, where + "the answer is wrong"
    assert i == len(trace), "there is more on the wire than expected"
    return "%d answers, %d silences, delays %d to %d ns" % (
        len(delays), len(frames) - len(delays), min(delays), max(delays))


def run(seed, mode="vary", phase=0, count=40, kinds=KINDS):
    requester = Requester(seed, mode, count, kinds)
    trace, _ = play(requester, CANDIDATE, "A", phase, limit=100_000_000)
    return judge(trace, requester.frames, requester.names)


# ---------------------------------------------------------------- the runs
REQUEST = """20000/A 25200/- 25850/A 26500/- 29100/A 29750/- 30400/A 33000/- 33650/A 36250/-
36900/A 38200/- 40150/A 42100/- 42750/A 44050/- 46000/A 46650/- 47300/A 49900/-
50550/A 52500/- 53150/A 53800/- 56400/A 59000/- 59650/A 61600/- 62900/A 64850/-
65500/A 67450/- 68750/A 69400/- 70050/A 72000/- 73300/A 73950/- 74600/A 77200/-
77850/A 79150/- 79800/A 80450/- 83050/A 85650/- 86300/A 86950/- 89550/A 90200/-
90850/A 98650/-"""


def test_the_requester_sends_the_worked_request():
    edges = [int(t) for t in re.findall(r"(\d+)/", REQUEST)]
    runs = frame([0x35, 0xCA, 0xB0], 0, min)
    assert [b - a for a, b in zip(edges, edges[1:])] == [ns for _, ns in runs]
    assert check([0x35, 0xCA]) == 0xB0 and decode(runs, 0) == [0x35, 0xCA]
    assert operation(37, [0x35, 0xCA]) == ([0x5A, 0xF0], 39) and check([0x5A, 0xF0]) == 0xF9
    assert sum(ns for _, ns in frame([0x5A, 0xF0, 0xF9], 1, min)) == 181300 - 102650


def test_the_worked_exchange():
    requester = Requester(0, "min", 1, ())
    requester.frames = [frame([0x35, 0xCA, 0xB0], 0, min)]
    requester.todo = list(requester.frames)
    trace, _ = play(requester, CANDIDATE, "A")
    sent = [int(t) for t in re.findall(r"(\d+)/", REQUEST)]
    assert [t for t, _ in trace[:len(sent)]] == sent
    judge(trace, requester.frames, requester.names)


def test_varying_times():
    run(1, "vary", 7)


def test_shortest_times():
    run(2, "min", 14)


def test_longest_times():
    run(3, "max", 20)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        seed, mode, phase = int(sys.argv[1]), sys.argv[2], int(sys.argv[3])
        print("PASS", seed, mode, phase, run(seed, mode, phase, *map(int, sys.argv[4:5])), flush=True)
    else:
        for name, test in list(globals().items()):
            if name.startswith("test_"):
                test()
                print("PASS", name, flush=True)
