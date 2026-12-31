"""My own test for candidate.py. The requester, the damage and the judge are written from the sheet.

    python3 test_candidate.py [--repo DIR] [--jobs N] [--phases 0,7,14,20] [--runs NAME,NAME] [--seeds N]
    REPO=DIR python3 -m pytest test_candidate.py

DIR is the unpacked repository. INVENTED_VERILOG=1 also runs the chip's Verilog
(after `make -C verif/replay`). The judge sees the wires only: it cuts the capture into
exchanges, decides itself which request is valid, and checks every bit and time of every answer.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import os
from pathlib import Path
import random
import sys
import time

HERE = Path(__file__).resolve().parent
CANDIDATE = HERE / "candidate.py"
WIRES = "ABCD"
QUIET, PIN = 20000, 250
TURN = (4000, 12000)


def find_repo(given=None):
    for d in (given, os.environ.get("REPO"), HERE / "mimic", HERE, Path.cwd(), *Path.cwd().parents):
        if d and (Path(d) / "verif/invented/play.py").is_file():
            return Path(d).resolve()
    raise SystemExit("where is the repository? --repo DIR or REPO=DIR")


# ---- the sheet, both directions -------------------------------------------------------------

def limits(k):
    return k * 650, k * 650 + 150


def fits(length, k):
    return limits(k)[0] <= length <= limits(k)[1]


def check(x):
    return (sum((1 << j % 8) * bin(a).count("1") for j, a in enumerate(x)) + sum(x)) % 256


def operate(s, x):
    y = []
    for a in x:
        y.append((a - s) % 256)
        s = (3 * s + a + 2) // 4
    return y, s


def groups(coded):
    """(mask, k) of every run between the leader's idle and the seal."""
    p, out = 0, []
    for b in coded:
        for shift in (6, 4, 2, 0):
            v = b >> shift & 3
            out += [(15 ^ (1 << v), 1), (1 << v, 1), (0, 1 + (p == v))]
            p = v
    return out


def grammar(coded, d):
    return [(1, 8 + d), (0, 3)] + groups(coded) + [(8, 12)]


def physical(mask, d):
    """Which wires are low: bit 0 is A. Answer pins are DCBA."""
    return mask if d == 0 else sum(1 << 3 - i for i in range(4) if mask >> i & 1)


def understand(runs, d):
    """runs: (logical mask, ns), idle at the end left out. The payload, or None."""
    end = next((i for i, (m, t) in enumerate(runs) if m == 8 and fits(t, 12)
                and (i + 1 == len(runs) or runs[i + 1][0] == 0)), None)
    if end is None:
        return None, len(runs)
    frame, cut = runs[:end + 1], end + 1
    if len(frame) < 3 or frame[0][0] != 1 or not fits(frame[0][1], 8 + d) or frame[1][0] or not fits(frame[1][1], 3):
        return None, cut
    body = frame[2:-1]
    if len(body) % 12 or not 2 <= len(body) // 12 <= 33:
        return None, cut
    p, coded = 0, []
    for i in range(0, len(body), 3):
        (m1, t1), (m2, t2), (m3, t3) = body[i:i + 3]
        if m2 not in (1, 2, 4, 8) or m1 != 15 ^ m2 or m3 or not fits(t1, 1) or not fits(t2, 1):
            return None, cut
        v = (1, 2, 4, 8).index(m2)
        if not fits(t3, 2 if v == p else 1):
            return None, cut
        p = v
        if i % 12 == 0:
            coded.append(0)
        coded[-1] = coded[-1] * 4 + v
    return (coded[:-1] if check(coded[:-1]) == coded[-1] else None), cut


# ---- the requester --------------------------------------------------------------------------

class Requester:
    """Sends frames, each a list of (mask, ns) without idle at its end, or (0, gap, frame ...) inside.
    The next frame starts when the wires have been idle for its own pause."""

    def __init__(self, frames):
        self.frames = [f if isinstance(f, tuple) else (QUIET, f) for f in frames]
        self.low, self.mine, self.queue, self.due = 0, 0, [], self.frames[0][0]

    def step(self, now, changes, wake):
        for w, v in changes.items():
            bit = 1 << WIRES.index(w)
            self.low = self.low & ~bit if v else self.low | bit
        drive = {}
        if wake and now == self.due:
            if not self.queue:
                t = now
                for mask, length in self.frames.pop(0)[1]:
                    self.queue.append((t, mask))
                    t += length
                self.queue.append((t, 0))
            _, mask = self.queue.pop(0)
            drive = {w: 0 if mask >> i & 1 else None for i, w in enumerate(WIRES) if (mask ^ self.mine) >> i & 1}
            self.mine = mask
            self.due = self.queue[0][0] if self.queue else None
        if changes and not self.queue:
            self.due = now + self.frames[0][0] if self.frames and not self.low else None
        return drive, self.due


# ---- the judge ------------------------------------------------------------------------------

class Wrong(AssertionError):
    pass


def need(truth, text, *more):
    if not truth:
        raise Wrong(text + " " + " ".join(map(str, more)))


def judge(trace, end, count, sent=None):
    """(exchanges, number of answers, number of silences). It decides alone which request is valid.
    `sent` is only used for silence: then the wires must show what the requester sent and no more."""
    low, last, moved, exchanges = 0, 0, {}, []
    for now, changes in trace:
        need(now > last, "time runs backwards", now)
        for w, v in changes.items():
            need(now - moved.get(w, -PIN) >= PIN, "two edges on a wire too close", w, now)
            moved[w] = now
        if not exchanges and now < QUIET:
            exchanges.append((now, [(0, now)]))         # too early after power-up: no valid request
        elif low == 0 and now - last >= QUIET:
            exchanges.append((now, []))
        else:
            exchanges[-1][1].append((low, now - last))
        for w, v in changes.items():
            bit = 1 << WIRES.index(w)
            low = low & ~bit if v else low | bit
        last = now
    need(low == 0 and end - last >= QUIET, "the wires are not quiet at the end")
    need(count is None or len(exchanges) == count, "number of exchanges", len(exchanges), count)
    s, answers, silences = 128, 0, 0
    for i, (at, runs) in enumerate(exchanges):
        x, cut = understand(runs, 0)
        rest = runs[cut:]
        if x is None:
            early = i == 0 and at < QUIET
            need(sent is None or runs[early:] == sent[i], "exchange %d at %d: no silence" % (i, at))
            silences += 1
            continue
        y, s = operate(s, x)
        name = "exchange %d at %d:" % (i, at)
        need(len(rest) > 1, name, "no answer")
        need(rest[0][0] == 0 and TURN[0] <= rest[0][1] <= TURN[1], name, "answer after", rest[0])
        got = [(physical(m, 1), t) for m, t in rest[1:]]
        want = grammar(y + [check(y)], 1)
        need([m for m, _ in got] == [m for m, _ in want], name, "masks of the answer")
        for (m, t), (_, k) in zip(got, want):
            need(fits(t, k), name, "a run of", t, "for", k)
        need(understand(got, 1) == (y, len(got)), name, "payload of the answer")
        answers += 1
    return exchanges, answers, silences


# ---- traffic --------------------------------------------------------------------------------

def chooser(r, mode):
    return {"min": min, "max": max, "vary": r.randint}[mode]


def frame(x, pick, d=0, c=None):
    coded = list(x) + [check(x) if c is None else c]
    return [(m, pick(*limits(k))) for m, k in grammar(coded, d)]


def data(r, n):
    kind = r.randrange(5)
    if kind == 0:
        return [r.choice((0, 255, 0x55, 0xAA, 0x1B, 0xE4))] * n
    if kind == 1:
        return [r.choice((0, 255)) for _ in range(n)]
    return [r.randrange(256) for _ in range(n)]


def off(r, k):
    """A length that is no legal one here, 100 ns from the limits of k = 1, 2, 3, 8, 9, 12."""
    while True:
        t = r.choice((r.randint(250, 2400), r.randint(250, 9000), limits(k)[0] - 100, limits(k)[1] + 100))
        if t >= 250 and all(t <= limits(j)[0] - 100 or t >= limits(j)[1] + 100 for j in (1, 2, 3, 8, 9, 12)):
            return t


def tidy(runs):
    """Join equal neighbours. None if a wire would move twice within 250 ns or at the start or end."""
    out = []
    for m, t in runs:
        if out and out[-1][0] == m:
            out[-1] = (m, out[-1][1] + t)
        else:
            out.append((m, t))
    while out and out[-1][0] == 0:
        out.pop()
    while out and out[0][0] == 0:
        out.pop(0)
    now, low, moved = 0, 0, {}
    for m, t in out + [(0, 0)]:
        for i in range(4):
            if (m ^ low) >> i & 1:
                if now - moved.get(i, -PIN) < PIN:
                    return None
                moved[i] = now
        low, now = m, now + t
    return out or None


def legal_distance(runs):
    """Every length is a legal one or 100 ns away from all of them (the promise of INTERFACE.txt)."""
    return all(t <= limits(k)[0] - 100 or t >= limits(k)[1] + 100 or fits(t, k)
               for _, t in runs for k in (1, 2, 3, 8, 12)) and all(t <= 19900 for m, t in runs if m == 0)


HIDDEN_KINDS = ("check", "unknown", "short", "timing")
MORE_KINDS = ("wrong_gap", "wrong_mask", "extra_run", "drop_run", "drop_group", "extra_group", "split", "glitch",
              "seal_time", "seal_mask", "seal_joined", "no_payload", "too_long", "answer_frame", "junk_before",
              "two_frames", "cut_then_frame", "early_seal", "lead_mask", "lead_gap", "skew", "tail", "lead_split")


def damage(r, x, pick, kind):
    f = frame(x, pick)
    n = len(f)
    i = r.randrange(n)
    body = r.randrange(2, n - 1)
    if kind == "check":
        return frame(x, pick, c=check(x) ^ r.choice((1, 1, r.randrange(1, 256))))
    if kind == "unknown":
        f[0] = (1, r.choice((pick(5850, 6000), pick(4550, 4700), off(r, 8), off(r, 8))))
    elif kind == "short":
        j = r.randrange(1, n)
        f = f[:j]
        while not f[-1][0]:
            f.pop()
        if r.randrange(2):
            f[-1] = (f[-1][0], r.randint(250, 550))
    elif kind == "timing":
        k = grammar(list(x) + [check(x)], 0)[body][1]
        f[body] = (f[body][0], off(r, k))
    elif kind == "wrong_gap":
        j = r.choice([j for j in range(4, n - 1, 3)])
        f[j] = (0, pick(*limits(1 if f[j][1] > 1000 else 2)))
    elif kind == "wrong_mask":
        f[body] = (r.choice([m for m in range(16) if m != f[body][0]]), f[body][1])
    elif kind == "extra_run":
        f.insert(i, (r.randrange(16), pick(*limits(r.choice((1, 1, 2, 12))))))
    elif kind == "drop_run":
        del f[i]
    elif kind == "drop_group":
        g = 2 + 3 * r.randrange((n - 3) // 3)
        del f[g:g + 3]
    elif kind == "extra_group":
        g = 2 + 3 * r.randrange((n - 3) // 3 + 1)
        v = r.randrange(4)
        f[g:g] = [(15 ^ (1 << v), pick(650, 800)), (1 << v, pick(650, 800)), (0, pick(*limits(r.choice((1, 2)))))]
    elif kind == "split":
        m, t = f[i]
        a = r.randint(250, 400)
        f[i:i + 1] = [(m, a), (r.randrange(16), pick(650, 800)), (m, pick(650, 800))]
    elif kind == "glitch":
        i = r.choice((0, 1, n - 1, i))
        m, t = f[i]
        g = r.randint(250, 500)
        a = r.randint(0, max(0, t - g))
        f[i:i + 1] = [q for q in ((m, a), (m ^ (1 << r.randrange(4)), g), (m, t - a - g)) if q[1] > 0]
    elif kind == "seal_time":
        f[-1] = (8, r.choice((7700, 8050, 2 * 7850, 7850 + 650, off(r, 12), pick(7150, 7300), pick(8450, 8600))))
    elif kind == "seal_mask":
        f[-1] = (r.choice([m for m in range(1, 16) if m != 8]), f[-1][1])
    elif kind == "seal_joined":
        f[-2:] = [f[-1]]
    elif kind == "no_payload":
        f = [(m, pick(*limits(k))) for m, k in grammar(r.choice(([], [0], [r.randrange(256)])), 0)]
    elif kind == "too_long":
        f = frame(data(r, r.choice((33, 33, 34, 36))), pick)
    elif kind == "answer_frame":
        f = [(physical(m, 1), t) for m, t in frame(x, pick, 1)] if r.randrange(2) else frame(x, pick, 1)
    elif kind == "junk_before":
        f = [(r.randrange(1, 16), r.randint(250, 9000)), (0, r.choice((r.randint(700, 9000), 19900)))] + f
    elif kind == "two_frames":
        f = frame(x, pick, c=check(x) ^ 1) + [(0, r.choice((r.randint(3000, 19000), 19900)))] + f
    elif kind == "cut_then_frame":
        j = r.randrange(1, n)
        f = f[:j] + [(0, r.choice((1950, 5000, r.randint(700, 19000), 19900)))] + frame(x, pick)
    elif kind == "early_seal":
        g = 2 + 3 * r.randrange((n - 3) // 3) + r.randrange(3)
        f = f[:g] + [(8, pick(7800, 7950)), (0, r.choice((700, 1350, 5000)))] + f[g:]
    elif kind == "lead_mask":
        f[0] = (r.choice([m for m in range(1, 16) if m != 1]), f[0][1])
    elif kind == "lead_gap":
        f[1] = (0, r.choice((pick(1300, 1450), pick(2600, 2750), off(r, 3), 1850, 2200)))
    elif kind == "skew":
        m = f[i][0]
        before = f[i - 1][0] if i else 0
        f.insert(i, (before ^ ((before ^ m) & r.randrange(1, 16)), r.randint(100, 240)))
    elif kind == "tail":
        f[-1:] = [f[-1], (r.randrange(1, 16), r.randint(100, 7000))]
    elif kind == "lead_split":
        a = r.randint(700, 4400)
        f[0:1] = [(1, a), (r.choice((0, 2, 3, 5, 9, 15)), r.randint(250, 700)), (1, max(300, f[0][1] - a - 500))]
    return f


def traffic(seed, mode, kinds, count=40, ok=None, longest=7):
    """Frames, and how many of them are valid. Every damaged frame is damaged in the eyes of the judge."""
    r = random.Random("%s %s" % (seed, mode))
    pick = chooser(random.Random("times %s" % seed), mode)
    frames, valid = [], 0
    bad = [k for k in kinds for _ in range(1)]
    places = set(r.sample(range(2, count), len(bad) * ((12 // len(bad)) if len(bad) <= 12 else 1)))
    bad = [bad[i % len(bad)] for i in range(len(places))]
    r.shuffle(bad)
    lengths = {0: 1, 1: 2, 3: 32, 9: 8, 12: 16, 28: 1, 35: 1}
    for i in range(count):
        n = lengths.get(i, r.randint(1, longest))
        x = data(r, n) if i else [0x35]
        if i not in places:
            frames.append(frame(x, pick))
            valid += 1
            continue
        kind = bad.pop()
        while True:
            f = tidy(damage(r, x, pick, kind))
            if f and legal_distance(f) and understand(f, 0)[0] is None:
                break
            x = data(r, r.randint(1, longest))
        frames.append(f)
    return frames, valid, count


def example():
    """The worked exchange of the sheet, as printed."""
    text = """20000/A 25200/- 27150/BCD 27800/A 28450/- 29750/ABC 30400/D 31050/- 31700/ACD 32350/B 33000/-
    33650/ACD 34300/B 34950/- 36250/ABC 36900/D 37550/- 38200/BCD 38850/A 39500/- 40150/ABD 40800/C 41450/- 42100/ABD
    42750/C 43400/- 44700/BCD 45350/A 46000/- 46650/BCD 47300/A 47950/- 49250/ABD 49900/C 50550/- 51200/ABC 51850/D
    52500/- 53150/D 60950/-"""
    points = [(int(a), sum(1 << WIRES.index(w) for w in b if w != "-")) for a, b in
              (p.split("/") for p in text.split())]
    return [(m, u - t) for (t, m), (u, _) in zip(points, points[1:])]


def longest(seed, mode):
    """The hardest case: 32 bytes, as fast or as slow as the sheet allows, one after another."""
    r = random.Random(seed)
    pick = chooser(random.Random("times %s" % seed), mode)
    rows = [[0x1B, 0xE4] * 16, [0] * 32, [255] * 32, data(r, 32), data(r, 32), [r.randrange(256) for _ in range(32)]]
    return [frame(x, pick) for x in rows], len(rows), len(rows)


def edges_of_the_rules(seed, mode):
    """Every kind of run at its shortest and at its longest legal length, and 100 ns outside."""
    frames, valid = [], 0
    r = random.Random(seed)
    for part in ("lead", "gap", "first", "second", "idle1", "idle2", "seal"):
        for far in (0, 1):
            for outside in (0, 100):
                x = [0x1B, 0x05]
                runs = grammar(x + [check(x)], 0)
                f = [(m, r.randint(*limits(k))) for m, k in runs]
                where = {"lead": [0], "gap": [1], "seal": [len(f) - 1],
                         "first": range(2, len(f) - 1, 3), "second": range(3, len(f) - 1, 3),
                         "idle1": [i for i in range(4, len(f) - 1, 3) if runs[i][1] == 1],
                         "idle2": [i for i in range(4, len(f) - 1, 3) if runs[i][1] == 2]}[part]
                if outside:
                    where = [r.choice(list(where))]
                for i in where:
                    f[i] = (f[i][0], limits(runs[i][1])[far] + (outside if far else -outside))
                frames.append(f)
                valid += not outside
    return frames, valid, len(frames)


def early_start(seed, mode):
    """20 us of idle rearm, 19.9 us do not. The judge puts the two frames into one exchange."""
    r = random.Random(seed)
    pick = chooser(r, "vary")
    good = lambda: frame([r.randrange(256), r.randrange(256)], pick)      # noqa: E731
    cut = lambda: tidy(good()[:r.randrange(1, 20)])                       # noqa: E731
    frames = []
    for _ in range(6):
        frames.append(cut() + [(0, 19900)] + good())
        frames.append(cut())
        frames.append(good())
    frames.append((123456, good()))
    frames.append((20001, good()))
    return frames, 8, 20


HIDDEN = {"like_hidden_" + m: (lambda s, m=m: traffic(s, m, HIDDEN_KINDS)) for m in ("vary", "min", "max")}
RUNS = {
    "example": lambda s: ([example()], 1, 1),
    **HIDDEN,
    "longest_min": lambda s: longest(s, "min"),
    "longest_max": lambda s: longest(s, "max"),
    "limits": lambda s: edges_of_the_rules(s, "vary"),
    "rearm": lambda s: early_start(s, "vary"),
    "power_up": lambda s: ([(19300, example()), example(), (50000, example())], 2, 3),    # see REPORT.md: not 19900
    "damage_vary": lambda s: traffic(s, "vary", HIDDEN_KINDS + MORE_KINDS, 60, longest=4),
    "damage_min": lambda s: traffic(s, "min", HIDDEN_KINDS + MORE_KINDS, 60, longest=4),
    "damage_max": lambda s: traffic(s, "max", HIDDEN_KINDS + MORE_KINDS, 60, longest=4),
}


def one(job):
    repo, name, seed, phase = job
    sys.path.insert(0, str(Path(repo) / "verif/invented"))
    from play import play
    frames, valid, count = RUNS[name](seed)
    began = time.time()
    plain = [f[1] if isinstance(f, tuple) else f for f in frames]
    try:
        trace, end = play(Requester(frames), str(CANDIDATE), WIRES, phase=phase, limit=200_000_000)
        exchanges, answers, silences = judge(trace, end, count, plain)
        need(answers == valid, "answers", answers, "of", valid)
        said = "PASS %d answers, %d silences" % (answers, silences)
        turns = [runs[c][1] for runs in (e[1] for e in exchanges) for c in [understand(runs, 0)[1]] if c < len(runs)
                 and understand(runs, 0)[0] is not None]
        if turns:
            said += ", answer after %d to %d ns" % (min(turns), max(turns))
    except Exception as error:      # noqa: BLE001
        said = "FAIL %s: %s" % (type(error).__name__, error)
    return "%-18s seed %-4d phase %-2d %s (%d frames, %.0f s)" % (name, seed, phase, said, len(plain), time.time() - began)


def test_example():
    line = one((find_repo(), "example", 1, 0))
    assert "PASS" in line, line


def test_everything():
    repo = find_repo()
    for name in RUNS:
        line = one((repo, name, 1, 7))
        assert "PASS" in line, line


def test_the_judge_notices():
    """The judge itself: a wrong bit, a wrong length, a wrong time and a missing answer."""
    request, answer = example(), frame([0xB5, 0x5D], min, 1)

    def capture(answer, turn=4000):
        t, trace, low = QUIET, [], 0
        for m, n in request + [(0, turn)] + answer + [(0, 0)]:
            changes = {w: 1 - (m >> i & 1) for i, w in enumerate(WIRES) if (m ^ low) >> i & 1}
            if changes:
                trace.append((t, changes))
            low, t = m, t + n
        return trace, t + QUIET

    wires = [(physical(m, 1), t) for m, t in answer]
    assert judge(*capture(wires), 1)[1] == 1
    bad = frame([0xB5, 0x5C], min, 1)
    for broken, turn in ((wires[:-2], 4000), (wires, 3999), (wires, 12001), ([], 0),
                         ([(physical(m, 1), t) for m, t in bad], 4000), ([(m, t) for m, t in answer], 4000),
                         (wires[:5] + [(wires[5][0], wires[5][1] - 1)] + wires[6:], 4000)):
        try:
            judge(*capture(broken, turn), 1)
        except Wrong:
            continue
        raise AssertionError("not noticed")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo")
    parser.add_argument("--jobs", type=int, default=os.cpu_count())
    parser.add_argument("--phases", default="0,7,14,20")
    parser.add_argument("--runs", default=",".join(RUNS))
    parser.add_argument("--seeds", type=int, default=1)
    parser.add_argument("--first", type=int, default=1)
    a = parser.parse_args()
    test_the_judge_notices()
    repo = find_repo(a.repo)
    jobs = [(repo, name, seed, int(phase)) for name in a.runs.split(",")
            for seed in range(a.first, a.first + a.seeds) for phase in a.phases.split(",")]
    failed = 0
    with ProcessPoolExecutor(a.jobs) as pool:
        for line in pool.map(one, jobs):
            print(line, flush=True)
            failed += "PASS" not in line
    print("%d runs, %d failed" % (len(jobs), failed))
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())
