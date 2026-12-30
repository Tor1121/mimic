"""Foxglove: a requester and a judge written from the sheet, for candidate.py.

    MIMIC=/path/to/mimic python3 test_candidate.py            every group below, some minutes
    MIMIC=/path/to/mimic python3 test_candidate.py runs 11 12 only these groups or seeds
    MIMIC=/path/to/mimic python3 -m pytest test_candidate.py  the same as tests

MIMIC is the unpacked repository. It is not needed if this file lies inside it, or beside it as `mimic`.
INVENTED_VERILOG=1 runs the chip's Verilog on every clock as well (after `make -C verif/replay`).

The groups:
    example   the worked exchange of the sheet, edge by edge for the request
    runs      40 requests as the brief describes them: three runs with varying times, one with the
              shortest and one with the longest, each at another phase
    limits    every length from 1 to 32 at both ends of the timing, and wrong lengths
    damage    every kind of damage I could think of, each followed by a good message
    idle      the 20 us of idle: after power-up, after an answer, after broken frames
"""
from concurrent.futures import ProcessPoolExecutor
import os
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
CANDIDATE = HERE / "candidate.py"


def find_play():
    places = [Path(os.environ["MIMIC"])] if "MIMIC" in os.environ else []
    for d in (HERE, *HERE.parents):
        places += [d, d / "mimic"]
    for d in places:
        if (d / "verif" / "invented" / "play.py").is_file():
            return str(d / "verif" / "invented")
    raise SystemExit("set MIMIC to the unpacked repository")


sys.path.insert(0, find_play())
from play import play  # noqa: E402

UNIT, SPREAD, QUIET = 650, 150, 20000
WIRES = "ABC"
LONG = {0: 8, 1: 9}                             # the leader, by direction
SHIFT = {0: 0, 1: 1}                            # logical bit 0 is A in a request, B in an answer


# ------------------------------------------------------------------ the sheet
def check_byte(x):
    return (sum((x[j] - x[j - 1]) ** 2 for j in range(len(x))) + x[0]) % 256


def pack(x):
    r = (len(x) + 1) // 2
    return [*x[:r], check_byte(x), *x[r:]]


def unpack(z):
    if not 2 <= len(z) <= 33:
        return None
    r = len(z) // 2                             # (n + 1) // 2 with n = len(z) - 1
    x = z[:r] + z[r + 1:]
    return x if check_byte(x) == z[r] else None


class State:
    def __init__(self):
        self.s = [4, 8, 15, 16]

    def answer(self, x):
        j = x[0] % 4
        y = [(self.s[j] + x[0]) % 256]
        self.s[j] = sum(x) % 256
        return y


def units(z, d):
    """The frame as (mask, k)."""
    out = [(1, LONG[d]), (0, 2)]
    for b in z:
        for i in range(4):
            v = b >> 2 * i & 3
            out += [(1, 1 + (v == 0)), (3, 1 + (v == 1)), (2, 1 + (v == 2)), (0, 1 + (v == 3))]
    return out + [(2, 12)]


def frame(z, d, pick):
    return [(m, pick(k * UNIT, k * UNIT + SPREAD)) for m, k in units(z, d)]


def decode(spans, d):
    """Coded bytes of a complete frame, or None. Every rule of the wire."""
    def k_of(t):
        return t // UNIT if t % UNIT <= SPREAD else None
    marks = [(m, k_of(t)) for m, t in spans]
    if marks[:2] != [(1, LONG[d]), (0, 2)] or marks[-1:] != [(2, 12)] or (len(marks) - 3) % 16:
        return None
    z, body = [], marks[2:-1]
    for at in range(0, len(body), 16):
        b = 0
        for i in range(4):
            four = body[at + 4 * i: at + 4 * i + 4]
            v = [k for _, k in four].index(2) if sorted(str(k) for _, k in four) == ["1", "1", "1", "2"] else None
            if v is None or [m for m, _ in four] != [1, 3, 2, 0]:
                return None
            b |= v << 2 * i
        z.append(b)
    return z


# ------------------------------------------------------------------ both ends of the wires
class Requester:
    """messages: a list of runs [(mask, ns), ...], or (extra idle, runs). Starts as early as the sheet allows."""

    def __init__(self, messages, first=QUIET):
        self.messages = [m if isinstance(m, tuple) else (0, m) for m in messages]
        self.queue, self.low, self.next = [], 0, None
        self.levels = dict.fromkeys(WIRES, 1)
        self.arm(0, first)

    def arm(self, t, quiet=QUIET):
        self.next = t + quiet + self.messages[0][0] if self.messages else None

    def step(self, t, changes, wake):
        drive = {}
        if wake and self.next == t:
            if not self.queue:
                _, runs = self.messages.pop(0)
                for mask, ns in runs:
                    self.queue.append((t, mask))
                    t += ns
                self.queue.append((t, 0))
            _, mask = self.queue.pop(0)
            drive = {w: 0 if mask >> i & 1 else None for i, w in enumerate(WIRES) if (mask ^ self.low) >> i & 1}
            self.low = mask
            self.next = self.queue[0][0] if self.queue else None
        if changes:
            self.levels.update(changes)
            if not self.queue:
                self.next = None
                if all(self.levels.values()):
                    self.arm(t)
        return drive, self.next


def exchanges(trace, end):
    """The capture cut at every idle of 20 us: [(start, [(mask, ns), ...]), ...]."""
    out, mask, last, edge = [], 0, 0, {}
    for t, changes in trace:
        for w in changes:
            assert t - edge.get(w, -250) >= 250, "two edges of %s within 250 ns" % w
            edge[w] = t
        if not mask and t - last >= QUIET:
            out.append((t, []))
        else:
            out[-1][1].append((mask, t - last))
        for w, level in changes.items():
            bit = 1 << WIRES.index(w)
            mask = mask & ~bit if level else mask | bit
        last = t
    assert mask == 0 and end - last >= QUIET, "the wires are not left idle"
    return out


def judge(messages, trace, end):
    """The answers, one or None for each message. An assertion fails if a wire or a time is wrong."""
    state, seen, answers = State(), exchanges(trace, end), []
    messages = [m[1] if isinstance(m, tuple) else m for m in messages]
    assert len(seen) == len(messages), "%d exchanges for %d messages" % (len(seen), len(messages))
    for number, (sent, (_, spans)) in enumerate(zip(messages, seen)):
        assert spans[:len(sent)] == sent, "message %d was disturbed" % number
        z = decode(sent, 0)
        x = unpack(z) if z else None
        rest = spans[len(sent):]
        if x is None:
            assert not rest, "message %d is damaged and got an answer" % number
            answers.append(None)
            continue
        assert rest, "message %d got no answer" % number
        assert rest[0][0] == 0 and 4000 <= rest[0][1] <= 12000, "message %d: answer after %s" % (number, rest[0])
        assert all(m & 1 == 0 for m, _ in rest), "message %d: the answer uses A" % number
        back = decode([(m >> 1, ns) for m, ns in rest[1:]], 1)
        y = state.answer(x)
        assert back is not None and unpack(back) == y, "message %d: %s instead of %s" % (number, back, y)
        answers.append(y)
    return answers


def exchange(messages, phase=0, first=QUIET):
    trace, end = play(Requester(messages, first), CANDIDATE, WIRES, phase)
    return judge(messages, trace, end), trace


# ------------------------------------------------------------------ what is sent
def picker(mode, seed):
    return {"min": min, "max": max}.get(mode) or random.Random(seed).randint


def runs_of_forty(seed, mode):
    """As the brief says: 40 requests, 28 good and 12 damaged ones, from the shortest to the longest."""
    r, pick = random.Random(seed), picker(mode, seed + 1)
    fixed = {0: 1, 1: 2, 3: 32, 5: 3, 6: 4, 9: 8, 12: 16, 28: 1, 35: 1, 39: 5}
    bad = dict(zip(r.sample([i for i in range(40) if i not in fixed and i not in (8, 16, 24, 32)], 12),
                   ["check", "leader", "short", "time"] * 3))
    out = []
    for i in range(40):
        x = [r.randrange(256) for _ in range(fixed.get(i, r.randint(1, 7)))]
        z = pack(x)
        if bad.get(i) == "check":
            z[len(z) // 2] ^= 1 << r.randrange(8)
        f = frame(z, 0, pick)
        if bad.get(i) == "leader":
            f[0] = (1, r.choice([5100, 5450, 5850, 6000, 6500, 7800, 650]))
        if bad.get(i) == "short":
            j = max(2, len(f) // 2)
            while not f[j - 1][0]:
                j -= 1
            f = f[:j]
        if bad.get(i) == "time":
            at = r.randrange(1, len(f) - 1)
            f[at] = (f[at][0], r.choice([550, 900, 1050, 1200, 1550]))
        out.append(f)
    return out


def damaged(r):
    """(name, message) for everything the sheet forbids. x has at least two bytes."""
    def fresh(n=None):
        x = [r.randrange(256) for _ in range(n or r.randint(2, 5))]
        return x, frame(pack(x), 0, r.randint)

    for ns in (550, 5100, 5450, 5850, 6000, 6500, 7800, 7950, 10400, 20500):
        _, f = fresh()
        yield "leader of %d ns" % ns, [(1, ns)] + f[1:]
    for mask in (2, 3, 4, 5, 7):
        _, f = fresh()
        yield "leader of mask %d" % mask, [(mask, f[0][1])] + f[1:]
    for ns in (300, 550, 650, 800, 900, 1200, 1550, 1950, 5300):
        _, f = fresh()
        yield "gap of %d ns" % ns, [f[0], (0, ns)] + f[2:]
    for where in ("first", "any", "last"):
        for ns in (300, 450, 550, 900, 1050, 1200, 1550, 1700, 2600, 5250, 7850):
            for part in range(4):                       # each of the four masks
                _, f = fresh()
                spots = range(2 + part, len(f) - 1, 4)
                at = {"first": spots[0], "last": spots[-1], "any": r.choice(spots)}[where]
                f[at] = (f[at][0], ns)
                yield "%s run of mask %d lasts %d ns" % (where, f[at][0], ns), f
    for mask in range(4):                               # a legal duration, but not in this group
        for longer in (0, 1):
            spots = []
            while not spots:
                _, f = fresh()
                spots = [i for i in range(2, len(f) - 1) if f[i][0] == mask and (f[i][1] < 1000) == bool(longer)]
            at = r.choice(spots)
            f[at] = (mask, 1300 if longer else 800)
            yield "%d long runs in a group" % (2 * longer), f
    for ns in (650, 1300, 5250, 7600, 7700, 8050, 8150, 15000, 19000, 25000):
        _, f = fresh()
        yield "seal of %d ns" % ns, f[:-1] + [(2, ns)]
    for mask in (1, 3, 4, 6, 7):
        _, f = fresh()
        yield "seal of mask %d" % mask, f[:-1] + [(mask, 7850)]
    for tail in ([(2, 4000), (3, 3850)], [(2, 4000), (0, 700), (2, 7850)], [(3, 1000), (2, 7850)],
                 [(2, 7850), (3, 700)], [(1, 700), (2, 7850)]):
        _, f = fresh()
        yield "seal %s" % tail, f[:-1] + tail
    for cut in (1, 2, 3, 4, 5, 6, 7, 9, 16, 17, 18, 19, 20, 21, 22, 33, 34, -4, -3, -2):
        _, f = fresh(3)
        while f[cut - 1][0] == 0:                       # a release ends it earlier
            cut -= 1
        yield "broken off after %d runs" % cut, f[:cut]
    for groups in (1, 2, 3):
        _, f = fresh(3)
        yield "%d groups are missing" % groups, f[:-1 - 4 * groups] + f[-1:]
        yield "%d groups too many" % groups, f[:-1] + f[2:2 + 4 * groups] + f[-1:]
    _, f = fresh()
    yield "no bytes", f[:2] + f[-1:]
    for order in ((1, 3, 0, 2), (3, 1, 2, 0), (2, 3, 1, 0), (1, 2, 3, 0), (1, 7, 2, 0), (5, 3, 2, 0), (1, 3, 6, 0), (1, 3, 2, 4)):
        _, f = fresh()
        at = 2 + 4 * r.randrange((len(f) - 3) // 4)
        for i, mask in enumerate(order):
            f[at + i] = (mask, f[at + i][1])
        yield "masks %s" % (order,), f
    for mask, other in ((1, 0), (1, 2), (1, 5), (3, 1), (3, 2), (2, 0), (0, 4), (0, 2)):    # a pulse inside a long run
        x, f = fresh()
        spots = [i for i in range(2, len(f) - 1) if f[i][0] == mask and f[i][1] > 1000]
        if spots:
            at = r.choice(spots)
            yield "mask %d for 300 ns inside mask %d" % (other, mask), \
                f[:at] + [(mask, 400), (other, 300), (mask, f[at][1] - 700)] + f[at + 1:]
    for where in ("first", "any", "any", "last"):       # C is low as well, for a whole run
        for part in range(4):
            _, f = fresh()
            spots = range(2 + part, len(f) - 1, 4)
            at = {"first": spots[0], "last": spots[-1], "any": r.choice(spots)}[where]
            f[at] = (f[at][0] | 4, f[at][1])
            yield "%s mask %d" % (where, f[at][0]), f
    for bit in range(8):
        x, _ = fresh()
        z = pack(x)
        z[len(z) // 2] ^= 1 << bit
        yield "check with bit %d wrong" % bit, frame(z, 0, r.randint)
        z = pack(x)
        at = r.choice([i for i in range(len(z)) if i != len(z) // 2])
        z[at] ^= 1 << bit
        if unpack(z) is None:
            yield "byte %d with bit %d wrong" % (at, bit), frame(z, 0, r.randint)
    for x in ([1], [0], [255], [128]):
        for wrong in (1, 128, 255):
            yield "one byte and a wrong check", frame([x[0], (x[0] + wrong) % 256], 0, r.randint)
    for z in ([7], [0], [0] * 34, [9] * 35, [0] * 40):
        yield "%d coded bytes" % len(z), frame(z, 0, r.randint)
    x = [r.randrange(256) for _ in range(33)]
    yield "33 bytes and their check", frame(pack(x), 0, r.randint)


# ------------------------------------------------------------------ the groups, as jobs for several processes
EXAMPLE_REQUEST = """20000/A 25200/- 26500/A 27150/AB 28450/B 29100/- 29750/A 30400/AB 31700/B 32350/-
33000/A 33650/AB 34300/B 34950/- 36250/A 37550/AB 38200/B 38850/- 39500/A 40150/AB
40800/B 41450/- 42750/A 43400/AB 44700/B 45350/- 46000/A 46650/AB 47300/B 48600/-
49250/A 49900/AB 50550/B 51850/- 52500/A 53150/AB 53800/B 55100/- 55750/A 56400/AB
57050/B 58350/- 59000/A 60300/AB 60950/B 61600/- 62250/A 62900/AB 63550/B 64200/-
65500/B 73300/-"""
EXAMPLE_ANSWER = """77300/B 83150/- 84450/B 85100/BC 86400/C 87050/- 87700/B 88350/BC 89000/C 89650/-
90950/B 91600/BC 92250/C 92900/- 94200/B 95500/BC 96150/C 96800/- 97450/B 98100/BC
99400/C 100050/- 100700/B 101350/BC 102000/C 102650/- 103950/B 104600/BC 105250/C
105900/- 107200/B 108500/BC 109150/C 109800/- 110450/C 118250/-"""


def spans_of(text):
    entries = [e.split("/") for e in text.split()]
    masks = [sum(1 << WIRES.index(w) for w in pins if w != "-") for _, pins in entries]
    times = [int(t) for t, _ in entries]
    return times[0], [(m, b - a) for m, a, b in zip(masks, times, times[1:])]


def job_example(phase):
    start, spans = spans_of(EXAMPLE_REQUEST)
    assert start == QUIET and frame([0x35, 0xA7, 0xCA], 0, min) == spans and decode(spans, 0) == [0x35, 0xA7, 0xCA]
    _, back = spans_of(EXAMPLE_ANSWER)
    assert frame([0x3D, 0x3D], 1, min) == [(m >> 1, ns) for m, ns in back]
    answers, _ = exchange([spans], phase)
    assert answers == [[0x3D]]
    return "the worked exchange"


def job_runs(seed, mode, phase):
    messages = runs_of_forty(seed, mode)
    answers, trace = exchange(messages, phase)
    assert len(answers) == 40 and answers.count(None) == 12
    return "seed %d, %s, phase %d: 40 requests, %d changes" % (seed, mode, phase, len(trace))


def job_limits(mode, phase, wrong):
    r, pick = random.Random(phase), picker(mode, phase)
    messages = [frame(pack([r.randrange(256) for _ in range(n)]), 0, pick) for n in range(1, 33)]
    messages += [frame(pack([b] * 32), 0, pick) for b in (0, 255)]
    if wrong:                                           # and lengths that must get silence
        messages = [frame([0] * m, 0, pick) for m in (1, 34, 64, 127, 128, 129, 150, 300)] + messages[:3]
    answers, _ = exchange(messages, phase)
    assert answers.count(None) == (8 if wrong else 0)
    return "%s, phase %d: %s" % (mode, phase, "wrong lengths" if wrong else "every length")


def job_damage(seed, phase, part, parts):
    r = random.Random(seed)
    names, messages = [], []
    for i, (name, message) in enumerate(damaged(r)):
        good = [r.randrange(256) for _ in range(r.randint(1, 3))]
        if i % parts == part:
            names.append(name)
            messages += [message, frame(pack(good), 0, r.randint)]
    skipped = [n for n in names if n in NOT_SEEN]
    messages = [m for n, *pair in zip(names, messages[::2], messages[1::2]) if n not in NOT_SEEN for m in pair]
    answers, _ = exchange(messages, phase)
    assert not any(answers[::2]) and all(answers[1::2])
    return "seed %d, phase %d: %d kinds of damage, a good message after each%s" % (
        seed, phase, len(messages) // 2, "; left out: %s" % skipped if skipped else "")


def job_idle(phase):
    r = random.Random(phase)

    def good(n=1):
        return frame(pack([r.randrange(256) for _ in range(n)]), 0, r.randint)
    # Late starts, right after an answer, and very late ones.
    exchange([good(), (1, good()), (17, good(2)), (100_000, good()), (3_000_000, good()), good(3)], phase)
    # A start 100 ns too early, after power-up and after each way a frame can break off, is not a start.
    # What follows is one exchange for the sheet, too: 20 us have not passed.
    for ends in ([], [(1, 5250)], [(1, 5250), (0, 1350), (1, 700)], [(1, 5250), (0, 1350), (1, 700), (3, 700)],
                 [(1, 5250), (0, 1350), (1, 700), (3, 700), (2, 1300)], [(4, 1000)], [(1, 3000)], [(7, 30000)],
                 good()[:-1] + [(2, 7000)], good()[:-1] + [(2, 9000)]):
        for early in (100, 300, 2000):
            whole = ends + [(0, QUIET - early)] + good(2) if ends else good(2)
            first = QUIET if ends else QUIET - early
            trace, end = play(Requester([whole, good()], first), CANDIDATE, WIRES, phase)
            if not ends:                                # (for the judge, power-up is an edge at 0)
                trace = [(t + early, c) for t, c in trace]
                end += early
                sent = len(whole)
                tail = exchanges(trace, end)[0][1][sent:]
                assert not tail, "an answer to a start %d ns too early after power-up" % early
                continue
            seen = exchanges(trace, end)
            assert len(seen) == 2 and seen[0][1] == whole, "started %d ns too early after %s" % (early, ends)
            assert len(seen[1][1]) > len(whole) - len(ends), "no answer after a false start"
    return "phase %d: 20 us of idle" % phase


NOT_SEEN = {"mask 1 for 300 ns inside mask 3"}          # REPORT.md, "What does not work"


def jobs(names, seeds):
    for name in names:
        if name == "example":
            yield from ((job_example, p) for p in (0, 7, 14, 20))
        elif name == "runs":
            for seed in seeds:
                for i, mode in enumerate(("vary", "vary", "vary", "min", "max")):
                    yield job_runs, seed * 100 + i, mode, (seed * 5 + 7 * i) % 21
        elif name == "limits":
            for i, mode in enumerate(("min", "max", "vary")):
                yield job_limits, mode, 7 * i, False
                yield job_limits, mode, 7 * i + 3, True
        elif name == "damage":
            for seed in seeds:
                yield from ((job_damage, seed, (7 * seed + 5 * part) % 21, part, 4) for part in range(4))
        elif name == "idle":
            yield from ((job_idle, p) for p in (0, 7, 14, 20))
        else:
            raise SystemExit("no group called " + name)


GROUPS = "example runs limits damage idle".split()


def perform(job):
    try:
        return True, "%s: %s" % (job[0].__name__[4:], job[0](*job[1:]))
    except Exception as error:
        return False, "%s%s: %s: %s" % (job[0].__name__[4:], job[1:], type(error).__name__, error)


def main(arguments):
    names = [a for a in arguments if not a.isdigit()] or GROUPS
    seeds = [int(a) for a in arguments if a.isdigit()] or [1]
    failed = 0
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        for good, text in pool.map(perform, jobs(names, seeds)):
            print("PASS" if good else "FAIL", text, flush=True)
            failed += not good
    print("%d failed" % failed if failed else "all passed")
    return int(failed > 0)


def pytest_generate_tests(metafunc):
    if "job" in metafunc.fixturenames:
        metafunc.parametrize("job", list(jobs(GROUPS, [1])), ids=lambda j: "-".join(map(str, (j[0].__name__[4:], *j[1:]))))


def test_candidate(job):
    good, text = perform(job)
    assert good, text


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
