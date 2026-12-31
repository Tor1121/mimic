"""Tests of candidate.py for Brookstone. The requester and the judge below come from the sheet only.

    MIMIC=/path/to/mimic python3 -m pytest -q test_candidate.py         all tests, about 15 minutes
    MIMIC=/path/to/mimic python3 test_candidate.py session 1 vary 7     one session: seed, mode, phase
    MIMIC=/path/to/mimic python3 test_candidate.py damage 1 7           one session of damage: seed, phase

MIMIC is the unpacked repository. Without it the test looks for mimic/ beside itself and above.
With INVENTED_VERILOG=1 every clock also runs on the Verilog (first: make -C verif/replay).
"""
import os
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
REPO = Path(os.environ.get("MIMIC") or next(
    (d / "mimic" for d in (HERE, *HERE.parents) if (d / "mimic/verif/invented/play.py").is_file()), "mimic"))
sys.path.insert(0, str(REPO / "verif" / "invented"))
from play import play  # noqa: E402

CANDIDATE = HERE / "candidate.py"
IDLE = 20000
TURN = (4000, 12000)
PINS = ("ABC", "BCA")               # what bits 0, 1, 2 of a mask sink: request, answer
LEADER = (8, 9)
SEAL = (7800, 7950)
LEGAL = ((650, 800), (1300, 1450), (5200, 5350), SEAL)              # in a request
LIMITS = (650, 800, 1300, 1450, 5200, 5350, 5850, 6000, *SEAL, IDLE)


# ---- the sheet ------------------------------------------------------------------------------------

def span(k):
    return k * 650, k * 650 + 150


def low(mask, d):
    """The wires a mask sinks, as a sorted string."""
    return "".join(sorted(PINS[d][i] for i in range(3) if mask >> i & 1))


def check(x):
    return (sum((a % 17) * (a // 17 + 1) for a in x) + x[0]) % 256


def operate(s, x):
    s = [min(s[0], min(x)), max(s[1], max(x))]
    return s, [s[0], s[1], (max(x) - min(x) + x[0]) % 256]


def runs(coded, d):
    """A frame as (mask, k), from the leader to the seal."""
    result = [(1, LEADER[d]), (0, 1)]
    for b in coded:
        for i in range(8):
            v = b >> i & 1
            result += [(1 << (i % 3), 1 + v), (7, 2 - v), (0, 1)]
    return result + [(4, 12)]


def frame(coded, d, pick):
    """A frame as (low wires, ns)."""
    return [(low(m, d), pick(*span(k))) for m, k in runs(coded, d)]


def decode(spans, d):
    """The payload of a frame that keeps every rule, or None."""
    def fits(j, mask, k):
        return spans[j][0] == low(mask, d) and span(k)[0] <= spans[j][1] <= span(k)[1]
    if len(spans) < 3 or len(spans) % 24 != 3:
        return None
    if not fits(0, 1, LEADER[d]) or not fits(1, 0, 1) or not fits(len(spans) - 1, 4, 12):
        return None
    bits = []
    for n, j in enumerate(range(2, len(spans) - 1, 3)):
        v = [v for v in (0, 1) if fits(j, 1 << (n % 8 % 3), 1 + v) and fits(j + 1, 7, 2 - v) and fits(j + 2, 0, 1)]
        if not v:
            return None
        bits += v
    coded = [sum(b << i for i, b in enumerate(bits[n:n + 8])) for n in range(0, len(bits), 8)]
    if not 2 <= len(coded) <= 33 or coded[0] != check(coded[1:]):
        return None
    return coded[1:]


def turn_end(spans):
    """How many runs belong to the request: up to the first seal that is released to idle."""
    for j, (wires, ns) in enumerate(spans):
        if wires == "C" and SEAL[0] <= ns <= SEAL[1] and (j + 1 == len(spans) or spans[j + 1][0] == ""):
            return j + 1
    return len(spans)


class Requester:
    """Sends frames, lists of (low wires, ns). Frame i starts gaps[i] ns after the last edge on the wires."""

    def __init__(self, frames, gaps=None):
        self.frames, self.gaps = list(frames), list(gaps or [IDLE] * len(frames))
        self.count, self.queue, self.drive, self.levels = 0, [], frozenset(), {}
        self.starts, self.due = [], self.gaps[0]

    def step(self, now, changes, wake):
        out = {}
        self.levels.update(changes)
        if wake and now == self.due:
            if not self.queue:
                self.starts.append(now)
                at = now
                for wires, ns in self.frames[self.count]:
                    self.queue.append((at, frozenset(wires)))
                    at += ns
                self.queue.append((at, frozenset()))
                self.count += 1
            _, new = self.queue.pop(0)
            out = {w: 0 if w in new else None for w in new ^ self.drive}
            self.drive = new
            self.due = self.queue[0][0] if self.queue else None
        if changes and not self.queue:
            more = self.count < len(self.frames) and all(self.levels.values())
            self.due = now + self.gaps[self.count] if more else None
        return out, self.due


def judge(trace, end, starts, frames):
    """Checks every edge of a capture. Returns (payload or None, ns from the request to the answer) per frame."""
    last, state, results = {}, [255, 0], []
    at, wires, spans = 0, "", []                    # spans: (start, low wires, ns)
    for now, changes in trace:
        for w, level in changes.items():
            assert level != (w not in wires), "%d: no change" % now
            assert now - last.get(w, -250) >= 250, "%d: %s is too fast" % (now, w)
            last[w] = now
        spans.append((at, wires, now - at))
        at, wires = now, "".join(sorted({w for w in "ABC" if changes.get(w, int(w not in wires)) == 0}))
    assert not wires and end - at >= IDLE, "the wires do not come to rest"
    for n, (start, sent) in enumerate(zip(starts, frames)):
        stop = starts[n + 1] if n + 1 < len(starts) else end
        seen = [(w, ns) for t, w, ns in spans if start <= t and t + ns < stop]
        cut = turn_end(sent)
        assert seen[:len(sent)] == list(sent), "request %d was disturbed" % n
        x, rest = decode(sent[:cut], 0), seen[len(sent):]
        if x is None:
            assert not rest, "request %d must get silence" % n
            results.append((None, None))
            continue
        state, y = operate(state, x)
        assert len(rest) > 1, "request %d got no answer" % n
        assert rest[0][0] == "" and TURN[0] <= rest[0][1] <= TURN[1], "request %d: answer after %s" % (n, rest[0])
        got = decode(rest[1:], 1)
        assert got == y, "request %d: answer %s instead of %s" % (n, got, y)
        results.append((x, rest[0][1]))
    assert len(results) == len(frames), "not every request was sent"
    return results


def talk(frames, gaps=None, phase=0):
    frames = [[("".join(sorted(w)), ns) for w, ns in f] for f in frames]
    requester = Requester(frames, gaps)
    trace, end = play(requester, CANDIDATE, "ABC", phase=phase)
    return judge(trace, end, requester.starts, frames)


# ---- one session of 40 requests --------------------------------------------------------------------

def picker(mode, r):
    return {"min": min, "max": max, "vary": r.randint}[mode]


def session(seed, mode="vary", phase=0):
    """All lengths from 1 to 32 come up over the seeds. 12 of the 40 are damaged, never the longest."""
    r = random.Random(seed)
    pick, frames, kinds = picker(mode, r), [], ["ok"] * 40
    for i, kind in zip(r.sample(range(2, 40), 12), ["check", "leader", "short", "timing"] * 3):
        kinds[i] = kind
    for i, kind in enumerate(kinds):
        n = 32 if i == 1 else r.choice((1, 1, 2, 3, 4, 5, 8, r.randint(1, 32)))
        x = [r.choice((0, 255, 128, r.randrange(256))) if i % 5 == 4 else r.randrange(256) for _ in range(n)]
        coded = [check(x), *x]
        if kind == "check":
            coded[0] ^= 1 << r.randrange(8)
        f = frame(coded, 0, pick)
        if kind == "leader":
            f[0] = "A", r.choice((r.randint(3000, 5100), r.randint(5450, 5750), r.randint(6100, 7700)))
        if kind == "short":
            f = f[:r.randrange(1, len(f))]
            while not f[-1][0]:
                f.pop()
        if kind == "timing":
            i = r.randrange(1, len(f) - 1)
            f[i] = f[i][0], r.choice((r.randint(300, 550), r.randint(900, 1200), r.randint(1550, 5000)))
        frames.append(f)
    results = talk(frames, phase=phase)
    assert [x is None for x, _ in results] == [kind != "ok" for kind in kinds]
    return results


# ---- every kind of damage ---------------------------------------------------------------------------

def clear(ns):
    """Illegal in a request, and 100 ns away from every limit."""
    return ns >= 100 and all(abs(ns - limit) >= 100 for limit in LIMITS) and not any(a <= ns <= b for a, b in LEGAL)


def wrong(r):
    while True:
        ns = r.choice((r.randint(100, 600), r.randint(850, 1250), r.randint(1500, 9000), r.randint(1500, 19900)))
        if clear(ns):
            return ns


def fair(spans):
    """Is this a damaged request that a test may send?"""
    at, wires, last = 0, "", {}
    for new, ns in [*spans, ("", 0)]:
        for w in set(new) ^ set(wires):
            if at - last.get(w, -250) < 250:
                return False
            last[w] = at
        at, wires = at + ns, new
    if any(not clear(ns) and not any(a <= ns <= b for a, b in LEGAL) for _, ns in spans):
        return False
    if any(not wires and ns >= IDLE for wires, ns in spans):        # that would be two requests
        return False
    cut = turn_end(spans)
    return cut == len(spans) or decode(spans[:cut], 0) is None


def tidy(spans):
    result = []
    for wires, ns in spans:
        wires = "".join(sorted(wires))
        if result and result[-1][0] == wires:
            ns += result.pop()[1]
        result.append((wires, ns))
    while result and not result[-1][0]:
        result.pop()
    while result and not result[0][0]:
        del result[0]
    return result


DAMAGE = ("time", "leader", "swap", "check", "none", "many", "bits", "lead wire", "mask", "skew", "cut", "seal", "early seal",
          "silence", "insert", "drop", "glitch", "second frame")


def damaged(kind, r, pick):
    """One request with this damage. By chance it may still be a good one. The judge decides."""
    while True:
        x = [r.randrange(256) for _ in range(33 if kind == "many" else r.choice((1, 1, 2, 3)))]
        coded = [check(x), *x]
        if kind == "check":
            coded[r.randrange(len(coded))] ^= 1 << r.randrange(8)
        if kind == "none":
            coded = coded[:r.randrange(2)]
        masks = runs(coded, 0)
        if kind == "swap":
            i = r.randrange(1, len(masks) - 1)
            masks[i] = masks[i][0], 3 - masks[i][1]
        if kind == "bits":
            i = 2 + 3 * r.randrange(8 * len(coded))
            del masks[i:i + r.choice((3, 6, 9, 12))]
        f = [(low(m, 0), pick(*span(k))) for m, k in masks]
        i = r.randrange(len(f))
        wires, ns = f[i]
        if kind == "time":
            f[i] = wires, wrong(r)
        if kind == "leader":
            f[0] = r.choice((("A", wrong(r)), (r.choice(("B", "C", "AB", "ABC")), f[0][1])))
        if kind == "lead wire":
            i = r.choice([j for j in range(2, len(f)) if len(f[j][0]) == 1])
            f[i] = r.choice([w for w in "ABC" if w != f[i][0]]), f[i][1]
        if kind == "mask":
            f[i] = r.choice(("AB", "AC", "BC", "ABC", "", "A", "B", "C")), ns
        if kind == "skew" and i + 1 < len(f):       # one wire is early or late, or a third one joins in
            d, a, b = r.randint(100, 300), set(wires), set(f[i + 1][0])
            between = a ^ {r.choice("ABC")}
            if r.random() < 0.5:
                f[i:i + 1] = [(wires, ns - d), (between, d)]
            else:
                f[i + 1:i + 2] = [(between, d), (f[i + 1][0], f[i + 1][1] - d)]
        if kind == "cut":
            f = f[:i + 1]
        if kind == "seal":
            f[-1] = r.choice((("AB"[i % 2], f[-1][1]), ("C", wrong(r))))
        if kind == "early seal":
            f[i:i if r.random() < 0.5 else len(f)] = [f[-1]]
        if kind == "silence":
            rest = f[i:] if r.random() < 0.5 else frame(coded, 0, pick)
            f = [*f[:i], ("", r.choice((19900, r.randint(1550, 19900)))), *rest]
        if kind == "insert":
            f.insert(i, (r.choice(("A", "B", "C", "ABC", "")), r.choice((pick(650, 800), pick(1300, 1450), wrong(r)))))
        if kind == "drop":
            del f[i]
        if kind == "glitch":
            a = r.randint(250, max(250, ns - 500))
            f[i:i + 1] = [(wires, a), (set(wires) ^ {r.choice("ABC")}, 250), (wires, ns - a - 250)]
        if kind == "second frame":                  # the seal closed the turn: a good frame now is too early
            f[i] = wires, wrong(r)
            f += [("", r.randint(1550, 19900)), *frame(coded, 0, pick)]
        f = tidy(f)
        if f and all(ns >= 100 for _, ns in f) and fair(f):
            return f


def damage(seed, phase=0):
    """Each kind of damage, followed by a good request."""
    r = random.Random(seed)
    pick = picker(("vary", "min", "max")[seed % 3], r)
    frames, gaps = [], []
    for kind in r.sample(DAMAGE, len(DAMAGE)):
        x = [r.randrange(256) for _ in range(r.choice((1, 2, 3)))]
        frames += [damaged(kind, r, pick), frame([check(x), *x], 0, pick)]
        gaps += [IDLE, r.choice((IDLE, IDLE, r.randint(IDLE, 70000)))]
    return talk(frames, gaps, phase)


# ---- pytest -----------------------------------------------------------------------------------------

EXAMPLE = """20000/A 25200/- 25850/A 27150/ABC 27800/- 28450/B 29100/ABC 30400/- 31050/C
32350/ABC 33000/- 33650/A 34950/ABC 35600/- 36250/B 37550/ABC 38200/- 38850/C
40150/ABC 40800/- 41450/A 42100/ABC 43400/- 44050/B 44700/ABC 46000/- 46650/A
47950/ABC 48600/- 49250/B 49900/ABC 51200/- 51850/C 53150/ABC 53800/- 54450/A
55100/ABC 56400/- 57050/B 58350/ABC 59000/- 59650/C 60950/ABC 61600/- 62250/A
62900/ABC 64200/- 64850/B 65500/ABC 66800/- 67450/C 75250/-"""


def test_the_sheets_example():
    entries = [e.split("/") for e in EXAMPLE.split()]
    printed = [(w.replace("-", ""), int(b) - int(a)) for (a, w), (b, _) in zip(entries, entries[1:])]
    assert printed == frame([0x3D, 0x35], 0, min) and check([0x35] * 3) == 0x4D
    assert talk([printed])[0][0] == [0x35]


def pytest_generate_tests(metafunc):
    if "mode" in metafunc.fixturenames:
        metafunc.parametrize("seed, mode, phase", [
            (1, "vary", 0), (2, "vary", 7), (3, "vary", 14), (4, "vary", 20), (5, "min", 3), (6, "max", 11)])
    elif "seed" in metafunc.fixturenames:
        metafunc.parametrize("seed, phase", [(1, 0), (2, 7), (3, 14), (4, 20), (5, 5), (6, 17)])


def test_session(seed, mode, phase):
    session(seed, mode, phase)


def test_damage(seed, phase):
    damage(seed, phase)


def test_every_limit():
    """Each kind of run at both limits, which is legal, and 100 ns beyond them, which is not."""
    x = [2, 0x51]
    masks, frames = runs([check(x), *x], 0), []
    for i in (0, 1, 2, 3, 4, 5, 23, 24, 25, 26, len(masks) - 2, len(masks) - 1):
        shortest, longest = span(masks[i][1])
        for ns in (shortest - 100, shortest, longest, longest + 100):
            f = frame([check(x), *x], 0, lambda a, b: a + 75)
            f[i] = f[i][0], ns
            frames.append(f)
    for phase in (0, 13):
        assert [y is not None for y, _ in talk(frames, phase=phase)] == [False, True, True, False] * (len(frames) // 4)


def test_long_messages_at_full_speed():
    frames = [frame([check(x), *x], 0, min) for x in ([255] * 32, [0] * 32, list(range(7, 39)))]
    too_long = frame([check([9] * 33), *[9] * 33], 0, min)
    results = talk([too_long, *frames, too_long, frames[0]], phase=7)
    assert [x is None for x, _ in results] == [True, False, False, False, True, False]


def test_pauses():
    """The pause between two requests: 20000 ns and a little more, in steps of a clock, and long ones."""
    f = frame([check([7]), 7], 0, min)
    gaps = [IDLE + n * 125 // 6 for n in (*range(16), *range(945, 965), 5000, 100000)]
    assert all(x == [7] for x, _ in talk([f] * len(gaps), gaps, 5))


if __name__ == "__main__":
    what, seed, *more = sys.argv[1:]
    found = session(int(seed), more[0], int(more[1])) if what == "session" else damage(int(seed), int(more[0]))
    delays = [delay for _, delay in found if delay]
    print("PASS: %d answers, %d silences, answers start %d to %d ns after the request"
          % (len(delays), len(found) - len(delays), min(delays), max(delays)))
