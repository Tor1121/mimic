"""A requester for Painted Fin (sheet 22), written from the sheet, and a judge that sees only the wires.

    python3 test_candidate.py                       a short run of everything (pytest works too)
    python3 test_candidate.py mixed MODE SEED PHASE 40 requests like those of the brief, MODE is vary, min or max
    python3 test_candidate.py damage SEED PHASE     every kind of damage, each followed by a good request
    python3 test_candidate.py limits RUN PHASE      one kind of run at both limits and 100 ns outside

The repository is looked for in MIMIC, then in the folders above this file (mimic/ or itself).
INVENTED_VERILOG=1 runs the chip's Verilog on every clock as well.
"""
import os
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent


def repository():
    places = [Path(os.environ["MIMIC"])] if "MIMIC" in os.environ else []
    for folder in (HERE, *HERE.parents, Path.cwd()):
        places += [folder, folder / "mimic"]
    for place in places:
        if (place / "verif/invented/play.py").is_file():
            return place.resolve()
    raise SystemExit("set MIMIC to the unpacked repository")


sys.path.insert(0, str(repository() / "verif/invented"))
from play import play  # noqa: E402

CANDIDATE = Path(os.environ.get("CANDIDATE", HERE / "candidate.py"))
QUIET = 20_000
LEAD, SEAL = {0: 8, 1: 9}, 12
PIN = {0: "ABC", 1: "ACB"}          # who has the weights 1, 2, 4


# ---- the sheet: bytes ----

def coded(x):
    return [sum((j + 1) * (x[j] // 2) + x[j] % 2 for j in range(len(x))) % 256] + list(x)


def operation(s, x):
    y = []
    for a in x:
        s = s[1:] + [a]
        y.append((a + sorted(s)[1]) % 256)
    return y, s


# ---- the sheet: runs. A run is (logical mask, k), on the wires (set of low wires, ns) ----

def body(data):
    runs = []
    for b in data:
        for shift in (6, 4, 2, 0):
            v = b >> shift & 3
            runs += [(1 + 2 * (v & 1), 1), (4 + 2 * (v >> 1), 1), (0, 1 + ((v == 1) | (v == 2)))]
    return runs


def frame(data, d=0):
    return [(1, LEAD[d]), (0, 2)] + body(data) + [(4, SEAL)]


def understood(spans, d):
    """The payload of a frame as it was on the wires, or None. spans: [(low wires, ns)]."""
    def is_run(span, masks, k):
        return span[0] in masks and 650 * k <= span[1] <= 650 * k + 150
    pins = PIN[d]
    spans = [(sum(1 << pins.index(w) for w in low), t) for low, t in spans]
    if len(spans) < 3 or (len(spans) - 3) % 12 or not is_run(spans[0], (1,), LEAD[d]):
        return None
    if not is_run(spans[1], (0,), 2) or not is_run(spans[-1], (4,), SEAL):
        return None
    groups = []
    for i in range(2, len(spans) - 1, 3):
        first, second, rest = spans[i:i + 3]
        if not is_run(first, (1, 3), 1) or not is_run(second, (4, 6), 1):
            return None
        v = first[0] >> 1 | second[0] & 2
        if not is_run(rest, (0,), 2 if v in (1, 2) else 1):
            return None
        groups.append(v)
    data = [groups[i] << 6 | groups[i + 1] << 4 | groups[i + 2] << 2 | groups[i + 3] for i in range(0, len(groups), 4)]
    return data[1:] if 2 <= len(data) <= 33 and coded(data[1:]) == data else None


# ---- the requester ----

class Requester:
    """Sends frames [(logical mask, ns)], each after `pause` ns of idle (at least 20000)."""

    def __init__(self, frames, pauses):
        self.frames, self.pauses = list(frames), list(pauses)
        self.low, self.edges, self.alarm = set(), [], self.pauses[0]
        self.own = 0

    def step(self, now, changes, wake):
        for w, level in changes.items():
            (self.low.discard if level else self.low.add)(w)
        drive = {}
        if wake and self.alarm == now:
            if not self.edges:
                t = now
                for mask, length in self.frames.pop(0) + [(0, 0)]:
                    self.edges.append((t, mask))
                    t += length
                self.pauses.pop(0)
            _, mask = self.edges.pop(0)
            drive = {w: 0 if mask >> i & 1 else None for i, w in enumerate("ABC") if (mask ^ self.own) >> i & 1}
            self.own = mask
            self.alarm = self.edges[0][0] if self.edges else None
            if not drive:
                raise ValueError("a run without an edge")
        if changes and not self.edges:
            self.alarm = now + self.pauses[0] if self.frames and not self.low else None
        return drive, self.alarm


# ---- the judge ----

def exchanges(trace, end):
    """[(start, [(low wires, ns)])], split at 20 us of idle."""
    low, last, found = frozenset(), 0, []
    recent = {}
    for t, changes in trace:
        for w, level in changes.items():
            assert t - recent.get(w, -250) >= 250, f"two edges on {w} within {t - recent[w]} ns at {t}"
            recent[w] = t
        if not low and t - last >= QUIET:
            found.append((t, []))
        else:
            found[-1][1].append((low, t - last))
        low = frozenset(low - {w for w, v in changes.items() if v} | {w for w, v in changes.items() if not v})
        last = t
    assert not low and end - last >= QUIET, "the wires are not idle at the end"
    return found


def judge(trace, end, frames):
    """Every answer must be the right one, on time and exact. Returns what was answered."""
    found, s, answers = exchanges(trace, end), [0, 0, 0], []
    turns = [f for f in frames]
    result = []
    for number, (start, spans) in enumerate(found):
        sent = turns.pop(0) if turns else None
        assert sent is not None, "more frames than were sent"
        parts = [(frozenset(w for i, w in enumerate("ABC") if m >> i & 1), t) for m, t in sent]
        # a frame that has 20 us of idle inside counts as two
        cut = next((i for i, (m, t) in enumerate(parts) if not m and t >= QUIET), None)
        if cut is not None:
            turns.insert(0, sent[cut + 1:])
            parts = parts[:cut]
        where = f"exchange {number} at {start}: "
        assert spans[:len(parts)] == parts, where + "somebody else was on the wires during the request"
        tail = spans[len(parts):]
        # the first exact seal that is released to idle ends the reception
        closed = next((i + 1 for i, (m, t) in enumerate(parts) if m == {"C"} and 7800 <= t <= 7950 and
                       (i + 1 == len(parts) or not parts[i + 1][0])), None)
        x = understood(parts[:closed], 0) if closed else None
        if x is None:
            assert not tail, where + "an answer to a damaged request"
            answers.append(None)
            result.append(None)
            continue
        assert closed == len(parts), "this judge does not know good requests with noise behind them"
        y, s = operation(s, x)
        assert len(tail) > 1, where + f"no answer to {len(x)} bytes"
        assert not tail[0][0] and 4000 <= tail[0][1] <= 12000, where + f"the answer starts after {tail[0][1]} ns"
        seen = understood(tail[1:], 1)
        assert seen == y, where + f"wrong answer {seen}, not {y}"
        answers.append(y)
        result.append(tail[0][1])
    assert not turns, "a frame is missing"
    return answers, result


def talk(frames, pauses=None, phase=0):
    pauses = pauses or [QUIET] * len(frames)
    trace, end = play(Requester(frames, pauses), CANDIDATE, "ABC", phase)
    answers, delays = judge(trace, end, frames)
    return answers, delays, trace


# ---- messages ----

def lengths(mode, seed=0):
    r = random.Random(f"times {seed}")
    pick = {"min": min, "max": max, "vary": r.randint}[mode]
    return lambda k: pick(650 * k, 650 * k + 150)


def timed(runs, pick):
    return [(m, pick(k)) for m, k in runs]


def mixed(mode, seed):
    """40 requests, 12 of them damaged."""
    r, pick = random.Random(seed), lengths(mode, seed)
    sizes = {0: 1, 1: 2, 3: 32, 5: 3, 7: 32, 12: 16, 20: 32, 28: 1, 35: 31, 39: 5}
    bad = r.sample([i for i in range(40) if i not in sizes], 12)
    kinds = dict(zip(bad, ["check", "leader", "short", "timing"] * 3))
    frames, valid = [], []
    for i in range(40):
        n = sizes.get(i, r.randint(1, 8))
        x = [r.randrange(256) for _ in range(n)]
        if i == 7:
            x = [r.choice((0, 3, 12, 15, 48, 51, 60, 63, 192, 195, 204, 207, 240, 243, 252, 255)) for _ in x]
        if i == 20:
            x = [r.choice((0, 255)) for _ in x]
        data, kind = coded(x), kinds.get(i)
        if kind == "check":
            data[0] ^= 1 << r.randrange(8)
        f = timed(frame(data), pick)
        if kind == "leader":
            f[0] = (1, r.choice((5100, 5450, r.randint(5850, 6000), r.randint(6500, 9000), r.randint(3000, 5100))))
        elif kind == "short":
            cut = r.randrange(2, len(f) - 1)
            f = f[:cut + (not f[cut - 1][0])]
        elif kind == "timing":
            j = r.randrange(1, len(f))
            m, t = f[j]
            k = next(k for k in (12, 8, 2, 1) if t >= 650 * k)
            wrong = [650 * k - 100, 650 * k + 250]
            f[j] = (m, r.choice(wrong))
        frames.append(f)
        valid.append(kind is None)
    pauses = [QUIET if mode != "vary" or r.random() < 0.7 else QUIET + r.randrange(30_000) for _ in frames]
    return frames, pauses, valid


def damages(seed):
    """(name, frame) for every kind of damage this file can think of."""
    r, pick = random.Random(seed), lengths("vary", seed)
    x = [r.randrange(256) for _ in range(3)]
    data = coded(x)
    good = timed(frame(data), pick)
    out = []

    def add(name, f):
        t, before, edges = 0, 0, {}
        for mask, length in f + [(0, 0)]:
            for bit in (1, 2, 4):
                if (mask ^ before) & bit:
                    if t - edges.get(bit, -250) < 250:
                        return              # not allowed even on damaged traffic
                    edges[bit] = t
            before, t = mask, t + length
        out.append((name, f))
    for t in (550, 1000, 4000, 5100, 5450, 5850, 6500, 7850, 9000, 25_000):
        add(f"leader of {t}", [(1, t)] + good[1:])
    for m in (2, 3, 4, 5, 6, 7):
        add(f"leader of mask {m}", [(m, good[0][1])] + good[1:])
    add("no leader", good[2:])
    for t in (650, 1200, 1550, 1950, 19_900):
        add(f"gap of {t}", [good[0], (0, t)] + good[2:])
    for t in (650, 5200, 7700, 8050, 9000, 30_000):
        add(f"seal of {t}", good[:-1] + [(4, t)])
    for m in (1, 2, 3, 5, 6, 7):
        add(f"seal of mask {m}", good[:-1] + [(m, good[-1][1])])
    for bit in range(8):
        add(f"check, bit {bit}", timed(frame([data[0] ^ 1 << bit] + x), pick))
    for i in range(1, len(data)):
        add(f"byte {i} changed", timed(frame(data[:i] + [data[i] ^ r.randrange(1, 256)] + data[i + 1:]), pick))
    add("no payload", timed(frame([0]), pick))
    add("nothing in the body", [good[0], good[1], good[-1]])
    add("33 bytes", timed(frame(coded([r.randrange(256) for _ in range(33)])), pick))
    add("36 bytes of zero", timed(frame([0] * 37), pick))
    for groups in (1, 2, 3, 5, 6, 7, 13, 14, 15):
        add(f"only {groups} groups", good[:2 + 3 * groups] + good[-1:])
    for cut in range(1, len(good)):
        if good[cut - 1][0]:
            add(f"ends after {cut} runs", good[:cut])
    for i in r.sample(range(2, len(good) - 1), 14):
        m, t = good[i]
        k = 2 if t >= 1300 else 1
        for wrong in (650 * k - 100, 650 * k + 250):
            add(f"run {i} of mask {m} is {wrong}", good[:i] + [(m, wrong)] + good[i + 1:])
        if m:
            other = r.choice([o for o in range(8) if o not in (m, good[i - 1][0], good[i + 1][0])])
            add(f"run {i} has mask {other}, not {m}", good[:i] + [(other, t)] + good[i + 1:])
        else:
            add(f"rest {i} of the other length", good[:i] + [(0, 2025 - t if t < 1000 else 725)] + good[i + 1:])
    for i in [i for i in range(2, len(good) - 1) if good[i][0]][:4]:        # B moves within a run
        m, t = good[i]
        add(f"B moves early in run {i}", good[:i] + [(m, 300), (m ^ 2, t - 300)] + good[i + 1:])
        add(f"B moves late in run {i}", good[:i] + [(m, t - 120), (m ^ 2, 120)] + good[i + 1:])
    i = next(i for i in range(2, len(good)) if good[i][0] == 1)
    add("A and C overlap", good[:i] + [(1, 600), (5, 120)] + good[i + 1:])
    add("A releases before C falls", good[:i] + [(1, 600), (0, 120)] + good[i + 1:])
    j = next(i for i in range(len(good)) if good[i][0] == 0 and i > 2)
    add("B pulse in a rest", good[:j] + [(0, 260), (2, 260), (0, 260)] + good[j + 1:])
    add("something on B only", [(2, 700)])
    add("junk after a bad check", timed(frame([data[0] ^ 1] + x), pick) + [(0, 5000)] + good)
    add("long idle in the body", good[:20 + (0 if good[19][0] == 0 else 1 if good[20][0] == 0 else 2)][:-1]
        + [(0, 20_000)] + good)
    return out


def damaged(seed, phase, part=slice(None)):
    r = random.Random(seed + 1000)
    pick = lengths("vary", seed + 1)
    frames, names = [timed(frame(coded([53, 202])), pick)], ["good"]
    for name, f in damages(seed)[part]:
        frames += [f, timed(frame(coded([r.randrange(256) for _ in range(r.randint(1, 3))])), pick)]
        names += [name, "good after " + name]
    answers, delays, _ = talk(frames, phase=phase)
    expected = 1 + len(damages(seed)[part]) + sum("long idle" in n for n in names[1::2])
    assert sum(a is not None for a in answers) == expected, (sum(a is not None for a in answers), expected)
    return len(frames)


RUNS = {"leader": 0, "gap": 1, "first": 2, "second": 3, "long": 4, "short": 7, "seal": -1}


def limits(run, phase, fine=8):
    """The run at both limits (must be answered) and 100 ns outside (must not), at several
    distances between the edge and the chip's clock."""
    data, r = coded([0x1B, 0x72]), random.Random(phase)
    frames, good = [], []
    for shift in range(0, 21, max(1, 21 // fine)):
        for side in (0, 1):
            for legal in (1, 0):
                f = timed(frame(data), lengths("min" if r.random() < .5 else "max"))
                i = RUNS[run]
                m, k = frame(data)[i]
                f[i] = (m, 650 * k + (150 if side else 0) + (0 if legal else 100 if side else -100))
                f[i - 1 if run != "leader" else 3] = (f[i - 1 if run != "leader" else 3][0], None)
                j = i - 1 if run != "leader" else 3
                k2 = frame(data)[j][1]
                f[j] = (f[j][0], 650 * k2 + shift)
                frames.append(f)
                good.append(bool(legal))
    pauses = [QUIET + r.randrange(21) for _ in frames]
    answers, _, _ = talk(frames, pauses, phase)
    assert [a is not None for a in answers] == good, [i for i, (a, g) in enumerate(zip(answers, good)) if (a is not None) != g]
    return len(frames)


# ---- for pytest, and without arguments ----

def test_the_sheet_agrees_with_itself():
    assert coded([0x35, 0xCA]) == [0xE5, 0x35, 0xCA]
    y, s = operation([0, 0, 0], [0x35, 0xCA])
    assert y == [0x35, 0xFF] and coded(y) == [0x1A, 0x35, 0xFF] and s == [0, 53, 202]
    f = timed(frame([0xE5, 0x35, 0xCA]), lengths("min"))
    assert sum(t for _, t in f) == 62250 - 20000 and f[-1] == (4, 7800)
    a = timed(frame([0x1A, 0x35, 0xFF], 1), lengths("min"))
    assert sum(t for _, t in a) == 107850 - 66250


def test_the_worked_exchange():
    answers, _, trace = talk([timed(frame([0xE5, 0x35, 0xCA]), lengths("min"))])
    assert answers == [[0x35, 0xFF]]
    assert trace[0] == (20000, {"A": 0}) and (62250, {"C": 1}) in trace


def test_a_long_pause():
    f = timed(frame(coded([200, 7])), lengths("max"))
    answers, _, _ = talk([f, f, f[:9], f, f], [3_000_000, 5_000_000, QUIET, 5_000_000, QUIET], 11)
    assert [a is not None for a in answers] == [True, True, False, True, True]


def test_mixed():
    run_mixed("vary", 1, 7)


def test_damage():
    damaged(1, 14)


def test_limits():
    for run in RUNS:
        limits(run, 3, 4)


def run_mixed(mode, seed, phase):
    frames, pauses, valid = mixed(mode, seed)
    answers, delays, trace = talk(frames, pauses, phase)
    assert [a is not None for a in answers] == valid, "the judge and the plan differ"
    times = [d for d in delays if d]
    return f"{len(frames)} requests, {len(trace)} events, answers after {min(times)} to {max(times)} ns"


def main(argv):
    if not argv:
        for name, test in list(globals().items()):
            if name.startswith("test_"):
                test()
                print("pass", name, flush=True)
    elif argv[0] == "mixed":
        print("pass", *argv, run_mixed(argv[1], int(argv[2]), int(argv[3])), flush=True)
    elif argv[0] == "damage":
        print("pass", *argv, damaged(int(argv[1]), int(argv[2])), "frames", flush=True)
    elif argv[0] == "limits":
        print("pass", *argv, limits(argv[1], int(argv[2])), "frames", flush=True)
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
