"""My own test of candidate.py: a requester written from the sheet, and a judge that sees only the wire.

    python3 -m pytest -q test_candidate.py              the quick set
    python3 test_candidate.py MODE SEED PHASE [KIND]    one run of 40 requests, MODE vary, min or max,
                                                        KIND plain, hard or edge (see `requests`)

It uses verif/invented/play.py of the repository. Set MIMIC to the repository's directory if it is not
beside this file, above it or in the current directory. With INVENTED_VERILOG=1 the Verilog runs as well.
"""
import os
from pathlib import Path
import random
import sys

import pytest

HERE = Path(__file__).resolve().parent
PLACES = [Path(p) for p in [os.environ.get("MIMIC")] if p]
for base in (HERE, *HERE.parents, Path.cwd()):
    PLACES += [base, base / "mimic"]
ROOT = next(p for p in PLACES if (p / "verif/invented/play.py").exists())
sys.path.insert(0, str(ROOT / "verif/invented"))
from play import play  # noqa: E402

CANDIDATE = HERE / "candidate.py"
QUIET = 20_000


# ---- the byte rules --------------------------------------------------------------------------------
def pack(x):
    c = (sum((a ^ x[0]) + j * a for j, a in enumerate(x)) + x[0]) % 256
    r = (len(x) + 1) // 2
    return x[:r] + [c] + x[r:]


def unpack(z):
    if not 2 <= len(z) <= 33:
        return None
    r = len(z) // 2                 # (n + 1) // 2 with n = len(z) - 1
    x = z[:r] + z[r + 1:]
    return x if pack(x) == z else None


def operate(s, x):
    y = []
    for a in x:
        s = [a, (s[1] + 1) % 256 if a == s[0] else 1]
        y.append(a ^ s[1])
    return s, y


# ---- the wire rules --------------------------------------------------------------------------------
def units(z):
    """The runs between leader and seal, as (low, k)."""
    out, b = [(0, 1)], 0
    for byte in z:
        for i in range(4):
            v = byte >> (6 - 2 * i) & 3
            out += [(1, 1 + (v ^ (b & 3)) % 4), (0, 5 if i == 3 else 1)]
        b = byte
    return out


def read(runs, d):
    """The coded bytes of a frame given as [(low, ns)], or None. The seal is the last run."""
    h = 9 if d else 8
    if len(runs) < 3 or not 650 * h <= runs[0][1] <= 691 * h - 1:
        return None
    u = runs[0][1] // h
    ks = []
    for low, ns in runs[1:]:
        k = [k for k in (1, 2, 3, 4, 5, 12) if k * u <= ns <= k * u + 150]
        if not k:
            return None
        ks.append((low, k[0]))
    if ks[-1] != (1, 12) or ks[0] != (0, 1) or len(ks) % 8 != 2:
        return None
    z, b = [], 0
    for at in range(1, len(ks) - 1, 8):
        byte = 0
        for i in range(4):
            (_, low), (_, high) = ks[at + 2 * i:at + 2 * i + 2]
            if low > 4 or high != (5 if i == 3 else 1):
                return None
            byte = byte << 2 | (low - 1) ^ (b & 3)
        z.append(byte)
        b = byte
    return z


def closes(run):
    return run[0] == 1 and 7800 <= run[1] <= 8430


# ---- the requests ----------------------------------------------------------------------------------
LENGTHS = {0: 1, 1: 2, 3: 32, 5: 3, 6: 4, 8: 31, 9: 8, 12: 16, 28: 1, 35: 1, 39: 5}
PLAIN = ["check", "unknown", "short", "timing"] * 3
HARD = ["low", "high", "gap", "seal", "leader", "empty", "one", "many", "long gap", "short gap", "glitch",
        "late seal", "second leader", "early", "idle", "long first gap"]


def frame(x, kind, pick, r):
    """The runs of one request. After the last one the wire is released."""
    z = pack(x)
    if kind == "check":
        z[r.randrange(len(z))] ^= 1 << r.randrange(8)
        if unpack(z):
            z[-1] ^= 1
    if kind == "empty":
        z = []
    if kind == "one":
        z = [z[0]]
    if kind == "many":
        z = pack([r.randrange(256) for _ in range(33)])
    leader = pick(5200, 5527)
    u = leader // 8
    ks = units(z) + [(1, 12)]
    if kind == "long gap":                      # five units inside a byte
        ks[2 + 2 * r.randrange(3)] = (0, 5)
    if kind == "long first gap":
        ks[0] = (0, 5)
    if kind == "short gap":                     # one unit after a byte
        ks[8] = (0, 1)
    if kind == "early":                         # the seal inside a byte
        ks = ks[:3 + 2 * r.randrange(3)] + [(1, 12)]
    runs = [(low, pick(k * u, k * u + 150)) for low, k in ks]

    def spoil(low, wanted, least, most):
        i = r.choice([i for i, (a, k) in enumerate(ks) if a == low and k in wanted])
        k = ks[i][1]
        runs[i] = (low, r.choice([k * u - least, k * u + 150 + most]))

    if kind == "timing":
        runs[1] = (1, 1000)
    if kind == "low":
        spoil(1, (1, 2, 3, 4), 100, 100)
    if kind == "gap":
        spoil(0, (5,), 100, 100)
    if kind == "high":
        spoil(0, (1,), 100, 100)
    if kind == "seal":
        spoil(1, (12,), 130, 130)
    if kind == "seal exact":
        spoil(1, (12,), 100, 100)
    if kind == "unknown":
        leader = r.choice([4000, 5100, 5627, 5627, 6000, 7000, 8000, 10600, 11000])
    if kind == "leader":
        leader = r.choice([250, 700, 5100, 5627])
    runs.insert(0, (1, leader))
    if kind == "short":                         # part of the body, then released from a low
        runs = runs[:2 * r.randrange(1, len(runs) // 2) + 1]
    if kind == "glitch":                        # 250 ns of the other level inside a run
        i = r.randrange(len(runs))
        low, ns = runs[i]
        if ns < 1300:
            i, (low, ns) = 0, runs[0]
        first = r.randint(250, ns - 500)
        runs[i:i + 1] = [(low, first), (1 - low, 250), (low, ns - 250 - first)]
    if kind == "late seal":
        runs[-1] = (1, r.choice([9000, 12000, 30000]))
    if kind == "second leader":                 # a bad frame is closed, and a good one follows too early
        runs[2] = (1, 1050)
        runs += [(0, r.choice([600, 3000, 12000]))] + frame(x, "ok", pick, r)
    if kind == "idle":                          # broken off, and a good one follows after too short an idle
        cut = 2 * r.randrange(1, len(runs) // 2) + 1
        runs = runs[:cut] + [(0, 19900)] + frame(x, "ok", pick, r)
    return runs


def requests(seed, kind):
    r = random.Random(seed)
    kinds = ["ok"] * 40
    free = [i for i in range(40) if i not in {*LENGTHS, 16, 24, 32}]
    damage = {"plain": PLAIN, "hard": HARD, "edge": ["seal exact"] * 12}[kind]
    for i, k in zip(r.sample(free, min(len(free), len(damage))), damage):
        kinds[i] = k
    before = 0
    for i, k in enumerate(kinds):
        x = [r.randrange(256) for _ in range(LENGTHS.get(i, r.randint(1, 7)))]
        if r.random() < .5:                     # runs of equal bytes, also from message to message
            x = [before if r.random() < .7 else b for b in x]
        if i == 0:
            x = [0x35, 0xCA]
        before = x[-1]
        yield k, x


class Requester:
    def __init__(self, messages, mode, seed):
        self.r = random.Random(seed ^ 0x5EED)
        self.pick = {"min": min, "max": max, "vary": self.r.randint}[mode]
        self.vary = mode == "vary"
        self.messages = list(messages)
        self.sent, self.count = [], []         # when each request began, and its number of edges
        self.edges, self.low, self.mine = [], False, 0
        self.next = QUIET

    def step(self, now, changes, wake):
        drive = {}
        if "A" in changes:
            self.low = not changes["A"]
        if wake and self.next == now:
            if not self.edges:
                kind, x = self.messages[len(self.sent)]
                runs, at = frame(x, kind, self.pick, self.r), now
                self.sent.append(now)
                for low, ns in runs:
                    self.edges.append((at, 0 if low else None))
                    at += ns
                self.edges.append((at, None))
                self.count.append(len(self.edges))
            drive = {"A": self.edges.pop(0)[1]}
            self.next = self.edges[0][0] if self.edges else None
        if changes and not self.edges:          # what the device does starts the idle time afresh
            more = self.r.choice([0, 0, 0, 1, 7, 150, 5000]) if self.vary else 0
            self.next = None if self.low or len(self.sent) == len(self.messages) else now + QUIET + more
        return drive, self.next


# ---- the judge -------------------------------------------------------------------------------------
def judge(trace, messages, sent, count):
    """Compares every exchange with the sheet. `messages` are only used to say what is expected of the
    kinds; the answers are calculated from what was on the wire."""
    times = [t for t, _ in trace]
    assert all(b - a >= 250 for a, b in zip(times, times[1:])), "edges too close"
    assert [c["A"] for _, c in trace] == [i % 2 for i in range(len(trace))]
    s, delays, last = [0, 0], [], None
    for i, (kind, x) in enumerate(messages):
        end = sent[i + 1] if i + 1 < len(sent) else 1 << 60
        edges = [t for t in times if sent[i] <= t < end]
        assert last is None or edges[0] - last >= QUIET
        last = edges[-1]
        runs = [(1 - j % 2, b - a) for j, (a, b) in enumerate(zip(edges, edges[1:]))]
        cut = next((j + 1 for j, run in enumerate(runs) if closes(run)), len(runs))
        z = read(runs[:cut], 0)
        got = unpack(z) if z is not None else None
        assert (got is not None) == (kind == "ok"), "the requester is wrong: %d %s" % (i, kind)
        if got is None:
            assert len(edges) == count[i], "request %d (%s) got an answer" % (i, kind)
            continue
        assert got == x
        s, y = operate(s, x)
        tail = runs[cut:]
        assert tail, "request %d (%d bytes) got no answer" % (i, len(x))
        delay, answer = tail[0][1], tail[1:]
        assert 4000 <= delay <= 12000, "request %d: the answer began after %d ns" % (i, delay)
        assert closes(answer[-1])
        z = read(answer, 1)
        assert z is not None, "request %d: the wire of the answer is wrong" % i
        assert unpack(z) == y, "request %d: wrong bytes" % i
        delays.append(delay)
    return delays


def trial(mode="vary", seed=1, phase=0, kind="plain", messages=None, start=QUIET):
    messages = list(requests(seed, kind)) if messages is None else messages
    requester = Requester(messages, mode, seed)
    requester.next = start
    trace, _ = play(requester, CANDIDATE, "A", phase=phase, limit=1_000_000_000)
    assert len(requester.sent) == len(messages)
    return judge(trace, messages, requester.sent, requester.count)


# ---- the tests -------------------------------------------------------------------------------------
WORKED = """20000/A 25200/- 25850/A 26500/- 27150/A 29750/- 30400/A 31700/- 32350/A 33650/-
36900/A 38850/- 39500/A 41450/- 42100/A 44050/- 44700/A 47300/- 50550/A 51850/-
52500/A 54450/- 55100/A 55750/- 56400/A 57050/- 60300/A 68100/-
72100/A 77950/- 78600/A 79250/- 79900/A 82500/- 83150/A 84450/- 85100/A 85750/-
89000/A 91600/- 92250/A 94850/- 95500/A 98100/- 98750/A 100700/- 103950/A 105250/-
105900/A 107850/- 108500/A 109150/- 109800/A 111100/- 114350/A 122150/-"""


def test_my_reading_of_the_sheet():
    trace = [(int(t), {"A": int(pins == "-")}) for t, pins in (e.split("/") for e in WORKED.split())]
    assert judge(trace, [("ok", [0x35, 0xCA])], [20000], [28]) == [4000]
    assert pack([0x35, 0xCA]) == [0x35, 0xFE, 0xCA] and pack([0x34, 0xCB]) == [0x34, 0xFE, 0xCB]
    assert operate([0, 0], [0x35, 0xCA]) == ([202, 1], [0x34, 0xCB])


@pytest.mark.parametrize("mode,seed,phase", [("min", 1, 0), ("max", 2, 7), ("vary", 3, 14), ("vary", 4, 20)])
def test_forty_requests(mode, seed, phase):
    trial(mode, seed, phase)


@pytest.mark.parametrize("mode,seed,phase", [("min", 5, 20), ("max", 6, 14), ("vary", 7, 7), ("vary", 8, 0)])
def test_every_kind_of_damage(mode, seed, phase):
    trial(mode, seed, phase, "hard")


@pytest.mark.parametrize("mode", ["min", "max"])
def test_longest_messages(mode):
    """A run of more than 255 equal bytes, 32 at a time, with damaged messages between."""
    messages = []
    for i in range(10):
        messages += [("ok", [7] * 32), (("seal", "check", "short")[i % 3], [7] * 32)]
    trial(mode, 9, 3, messages=messages)


@pytest.mark.parametrize("phase", [0, 20])
def test_power_up(phase):
    """20,000 ns of idle after power-up are enough, 19,900 are not."""
    assert len(trial("min", 1, phase, messages=[("ok", [1, 2])])) == 1
    with pytest.raises(AssertionError, match="got no answer"):
        trial("min", 1, phase, messages=[("ok", [1, 2])], start=19_900)


if __name__ == "__main__":
    mode, seed, phase, *kind = sys.argv[1:]
    delays = trial(mode, int(seed), int(phase), *kind)
    print("PASS", *sys.argv[1:], "%d answers after %d to %d ns" % (len(delays), min(delays), max(delays)))
