"""My own test of candidate.py for Rain Barrel, written from the sheet alone.

    MIMIC=/path/to/mimic python3 test_candidate.py [--seed N] [--mode vary|min|max] [--phase NS]
    MIMIC=/path/to/mimic python3 -m pytest test_candidate.py
    INVENTED_VERILOG=1 ...                      runs the chip's Verilog as well

MIMIC is the unpacked repository (default: ./mimic or the directory above). The requester
sends its frames 20000 ns after the last edge on the wires and never looks at what the
device means. Afterwards `judge` reads the trace: only levels and times.
"""
import argparse
import os
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
CANDIDATE = HERE / "candidate.py"
for root in (os.environ.get("MIMIC"), HERE / "mimic", HERE.parent / "mimic", HERE.parent):
    if root and (Path(root) / "verif/invented/play.py").is_file():
        sys.path.insert(0, str(Path(root).resolve() / "verif/invented"))
        break
from play import play  # noqa: E402

WIRES, QUIET = "ABC", 20000


# ---- the sheet, page 2

def check(x):
    return (max(x) ^ min(x) ^ sum((j + 7) * a for j, a in enumerate(x))) % 256


def pack(x, wrong=0):
    return x[::2] + [check(x) ^ wrong] + x[1::2]


def unpack(coded):
    n = len(coded) - 1
    if not 1 <= n <= 32:
        return None
    middle = (n + 1) // 2
    x = [None] * n
    x[::2], x[1::2] = coded[:middle], coded[middle + 1:]
    return x if check(x) == coded[middle] else None


def operate(s, x):
    s, y = list(s), []
    for a in x:
        j = a % 5
        s[j] = (s[j] + 1 + a // 5) % 256
        y.append(s[j])
    return y, s[1:] + s[:1]


# ---- page 1. A frame is a list of (mask, ns). Masks are counted from bit 0 = A in a request, C in an answer

def frame(coded, d, pick):
    runs = [(1, pick(8 + d)), (0, pick(1))]
    for byte in coded:
        for v in (byte & 15, byte >> 4):
            runs += [(1 << v % 3, pick(1)), (0, pick(1)), (1 << v // 3 % 3, pick(1)), (0, pick(1 + v // 9))]
    return runs + [(4, pick(12))]


def lasts(run, mask, k):
    return run[0] == mask and 650 * k <= run[1] <= 650 * k + 150


def read(runs, d):
    """The payload, or None if anything at all is wrong."""
    if len(runs) < 3 or not lasts(runs[0], 1, 8 + d) or not lasts(runs[1], 0, 1) or not lasts(runs[-1], 4, 12):
        return None
    body, coded = runs[2:-1], []
    if len(body) % 8:
        return None
    for i in range(0, len(body), 4):
        one, space, two, tail = body[i:i + 4]
        lanes = [k for k in range(3) if lasts(one, 1 << k, 1)], [k for k in range(3) if lasts(two, 1 << k, 1)]
        tails = [k for k in range(2) if lasts(tail, 0, 1 + k)]
        if not (lanes[0] and lanes[1] and tails and lasts(space, 0, 1)):
            return None
        v = lanes[0][0] + 3 * lanes[1][0] + 9 * tails[0]
        if v > 15:
            return None
        if i % 8:
            coded[-1] |= v << 4
        else:
            coded.append(v)
    return unpack(coded)


class Requester:
    """Sends each frame after `gaps[i]` ns of idle, counted from the last edge of anybody."""

    def __init__(self, frames, gaps=None):
        self.frames, self.gaps = frames, gaps or [QUIET] * len(frames)
        self.index, self.queue, self.mask, self.low, self.next = 0, [], 0, set(), self.gaps[0]

    def step(self, now, changes, wake):
        drive = {}
        if wake and not self.queue and self.next == now:
            t = now
            for mask, ns in self.frames[self.index]:
                self.queue.append((t, mask))
                t += ns
            self.queue.append((t, 0))
            self.index += 1
        if wake and self.queue and self.queue[0][0] == now:
            _, new = self.queue.pop(0)
            drive = {w: 0 if new >> i & 1 else None for i, w in enumerate(WIRES) if (new ^ self.mask) >> i & 1}
            self.mask = new
        for wire, level in changes.items():
            (self.low.discard if level else self.low.add)(wire)
        if self.queue:
            self.next = self.queue[0][0]
        elif changes:
            self.next = now + self.gaps[self.index] if not self.low and self.index < len(self.frames) else None
        return drive, self.next if self.next is None or self.next > now else None


def exchanges(trace, end):
    """Cut the trace at every idle time of 20000 ns or more: lists of (set of low wires, ns)."""
    low, last, groups, recent = frozenset(), 0, [], {}
    for now, changes in trace:
        for wire in changes:
            assert now - recent.get(wire, -250) >= 250, "two edges of %s too close at %d" % (wire, now)
            recent[wire] = now
        if not low and now - last >= QUIET:
            groups.append([])
        else:
            groups[-1].append((low, now - last))
        low = frozenset(low - {w for w in changes if changes[w]} | {w for w in changes if not changes[w]})
        last = now
    assert not low and end - last >= QUIET
    return groups


def masks(runs, pins):
    return [(sum(1 << pins.index(w) for w in low), ns) for low, ns in runs]


def judge(trace, end, frames):
    """The answers (None is silence), each checked in every bit and time against the request on the wires."""
    s, answers, groups = [0] * 5, [], exchanges(trace, end)
    assert len(groups) == len(frames), "%d exchanges, not %d" % (len(groups), len(frames))
    for i, (runs, sent) in enumerate(zip(groups, frames)):
        request, rest = masks(runs[:len(sent)], "ABC"), runs[len(sent):]
        assert request == sent, "request %d was disturbed" % i
        x = read(request, 0)
        if x is None:
            assert not rest, "request %d: an answer to a damaged request" % i
            answers.append(None)
            continue
        y, s = operate(s, x)
        assert rest, "request %d: no answer" % i
        assert not rest[0][0] and 4000 <= rest[0][1] <= 12000, "request %d: answer after %d ns" % (i, rest[0][1])
        assert read(masks(rest[1:], "CBA"), 1) == y, "request %d: wrong answer" % i
        answers.append(y)
    return answers


# ---- requests

DAMAGE = ("check", "leader time", "leader mask", "cut", "run", "seal time", "seal mask", "two lanes",
          "lane changes", "half a byte", "above 15", "no bytes", "one byte", "too long")


def joined(runs):
    result = []
    for mask, ns in runs:
        if result and result[-1][0] == mask:
            result[-1] = (mask, result[-1][1] + ns)
        else:
            result.append((mask, ns))
    return result


def damaged(kind, x, pick, r):
    f = frame(pack(x), 0, pick)
    pulses, body = range(2, len(f) - 1, 2), range(1, len(f) - 1)
    if kind == "check":
        return frame(pack(x, r.choice([1, 128, 255])), 0, pick)
    if kind == "leader time":
        f[0] = (1, r.choice([650, 1300, 5100, 5450, 5850, 6500, 7800]))
    elif kind == "leader mask":
        f[0] = (r.randint(2, 7), f[0][1])
    elif kind == "cut":
        f = f[:r.choice([1, *(i + 1 for i in pulses)])]
    elif kind == "run":
        i = r.choice(body)
        f[i] = (f[i][0], r.choice([250, 450, 550, 900, 1050, 2500, 7875, *((1375, 5275) if f[i][0] else (1200, 1550, 19900))]))
    elif kind == "seal time":
        f[-1] = (4, r.choice([700, 5275, 7700, 8050, 9000]))
    elif kind == "seal mask":
        f[-1] = (r.choice([1, 2, 1, 2, 3, 5, 6, 7]), f[-1][1])
    elif kind == "two lanes":
        i = r.choice(pulses)
        f[i] = (r.choice([3, 5, 6, 7]), f[i][1])
    elif kind == "lane changes":
        i = r.choice(pulses)
        other = r.choice([m for m in (1, 2, 4) if m != f[i][0]])
        f[i:i + 1] = [(f[i][0], 350), (other, 350)]
    elif kind == "half a byte":
        if r.random() < .5:
            del f[-5:-1]
        else:                       # whole bytes with a right check, and then four bits more
            f[-1:-1] = [(1, pick(1)), (0, pick(1)), (1, pick(1)), (0, pick(1))]
    elif kind == "above 15":
        i = 2 + 4 * r.randrange((len(f) - 3) // 4)
        f[i:i + 4] = [(r.choice([2, 4]), pick(1)), (0, pick(1)), (4, pick(1)), (0, pick(2))]
    elif kind == "no bytes":
        f = f[:2] + f[-1:]
    elif kind == "one byte":
        f = f[:10] + f[-1:]
    elif kind == "too long":
        f = frame(pack([r.randrange(256) for _ in range(r.choice([33, 34, 40]))]), 0, pick)
    return joined(f)


def picker(mode, r):
    return {"vary": lambda k: r.randint(650 * k, 650 * k + 150), "min": lambda k: 650 * k,
            "max": lambda k: 650 * k + 150}[mode]


def requests(seed, mode):
    """40 requests. Every kind of damage comes once, and a good request follows each of them."""
    r = random.Random(seed)
    pick, frames, bad = picker(mode, r), [], list(DAMAGE)
    r.shuffle(bad)
    sizes = [1, 2, 32, 3, 31, 16, 32, 1]
    for i in range(40):
        n = sizes.pop(0) if i % 5 not in (1, 3) and sizes else r.randint(1, 7)
        x = [r.choice([r.randrange(256), r.randrange(256), 0, 255]) for _ in range(n)]
        frames.append(damaged(bad.pop(), x, pick, r) if i % 5 in (1, 3) and bad else frame(pack(x), 0, pick))
    return frames


def run(seed, mode="vary", phase=0, gaps=None):
    frames = requests(seed, mode)
    answers = judge(*play(Requester(frames, gaps), CANDIDATE, WIRES, phase), frames)
    assert answers.count(None) == len(DAMAGE)
    return answers


# ---- tests

EXAMPLE = """20000/A 25200/- 25850/C 26500/- 27150/B 27800/- 28450/A 29100/- 29750/B 30400/- 31050/A 31700/-
32350/B 33000/- 34300/A 34950/- 35600/B 36250/- 36900/B 37550/- 38200/A 38850/- 40150/A 40800/- 41450/B
42100/- 43400/C 51200/-"""
EXAMPLE_ANSWER = """55200/C 61050/- 61700/A 62350/- 63000/C 63650/- 64950/C 65600/- 66250/C 66900/- 67550/B 68200/-
68850/A 69500/- 70150/A 70800/- 71450/C 72100/- 73400/C 74050/- 74700/C 75350/- 76650/A 77300/- 77950/C
78600/- 79250/A 87050/-"""


def printed(text, pins):
    at = [(int(t), "".join(w).strip("-")) for t, w in (e.split("/") for e in text.split())]
    return [(sum(1 << pins.index(w) for w in wires), after - t) for (t, wires), (after, _) in zip(at, at[1:])]


def test_my_reading_of_the_sheet():
    shortest = picker("min", None)
    assert pack([0x35, 0xCA]) == [0x35, 0x3C, 0xCA] and pack([0x0B, 0x29]) == [0x0B, 0xB7, 0x29]
    assert operate([0] * 5, [0x35, 0xCA]) == ([0x0B, 0x29], [0, 41, 11, 0, 0])
    assert printed(EXAMPLE, "ABC") == frame([0x35, 0x3C, 0xCA], 0, shortest)
    assert printed(EXAMPLE_ANSWER, "CBA") == frame([0x0B, 0xB7, 0x29], 1, shortest)


def test_the_worked_exchange():
    frames = [printed(EXAMPLE, "ABC")]
    assert judge(*play(Requester(frames), CANDIDATE, WIRES), frames) == [[0x0B, 0x29]]


def test_limits_at_every_moment():
    """Short requests with the leader and the first gap at their limits. The idle time moves the start
    through the inner loops of the chip and between its clock edges. (This found an error.)"""
    for seed in (1, 2):
        r, frames, gaps = random.Random(seed), [], []
        for _ in range(80):
            f = frame(pack([r.randrange(256)]), 0, picker("min", r))
            f[0], f[1] = r.choice([((1, 5200), (0, 650))] * 7 + [((1, 5350), (0, 800))])
            frames.append(f)
            gaps.append(r.randint(QUIET, QUIET + 6000))
        assert None not in judge(*play(Requester(frames, gaps), CANDIDATE, WIRES, 7 * seed), frames)


def test_after_a_message_that_breaks_off():
    """Two runs or less, or a cut anywhere, and the next request exactly 20000 ns later. Or 19900: that one
    is no request yet, it must get silence, and the 20000 ns begin again. (This found an error too.)"""
    r, frames, gaps, expected = random.Random(8), [], [], []
    pick = picker("vary", r)
    for i in range(36):
        whole = frame(pack([i]), 0, pick)
        part = [[(r.choice([1, 1, 2, 4, 7]), r.randint(250, 5100))], whole[:1], [(1, r.randint(5450, 9000))],
                whole[:r.randrange(3, len(whole), 2)]][i % 4]
        frames += [part, frame(pack([i]), 0, pick)]
        gaps += [QUIET, QUIET - 100 if i % 6 == 5 else QUIET]
        expected += [False, i % 6 != 5]
    trace, end = play(Requester(frames, gaps), CANDIDATE, WIRES, 3)
    s, answered, at, groups = [0] * 5, 0, 0, exchanges(trace, end)
    for sent, before, good in zip(frames, gaps, expected):
        if before < QUIET:                  # in one piece with the message before it
            assert masks(groups[at - 1], "ABC")[-len(sent):] == sent, "an answer after 19900 ns"
            continue
        runs, at = groups[at], at + 1
        assert masks(runs[:len(sent)], "ABC") == sent
        if good:
            y, s = operate(s, read(sent, 0))
            assert len(runs) > len(sent), "no answer"
            assert 4000 <= runs[len(sent)][1] <= 12000 and read(masks(runs[len(sent) + 1:], "CBA"), 1) == y
            answered += 1
    assert at == len(groups) and answered == 30


def test_closed_is_closed():
    """More pulses after the seal, or a pulse of the seal's length on C in the middle: the seal closes the
    message, good or damaged, and what follows changes nothing. (The third error that was found.)"""
    r, frames, sizes, gaps = random.Random(9), [], [], []
    pick = picker("vary", r)
    for i in range(36):
        f = frame(pack([r.randrange(256) for _ in range(r.randint(1, 3))], i % 3 == 1), 0, pick)
        sizes.append(len(f))
        if i % 3 < 2:
            for _ in range(r.randint(1, 3)):
                f += [(0, r.randint(250, 900)), (r.choice([1, 2, 4, 7]), r.randint(250, 800))]
        frames.append(f)
        gaps.append(r.randint(QUIET, QUIET + 1000))
    groups, s = exchanges(*play(Requester(frames, gaps), CANDIDATE, WIRES, 11)), [0] * 5
    assert len(groups) == len(frames)
    for i, (runs, sent, size) in enumerate(zip(groups, frames, sizes)):
        assert masks(runs[:len(sent)], "ABC") == sent
        rest = runs[len(sent):]
        if i % 3 == 1:
            assert not rest, "an answer to a wrong check"
            continue
        y, s = operate(s, read(sent[:size], 0))
        assert rest, "no answer"
        assert 4000 <= sum(ns for _, ns in sent[size:]) + rest[0][1] <= 12000
        assert read(masks(rest[1:], "CBA"), 1) == y


def test_any_idle_time():
    r = random.Random(5)
    run(5, "vary", 3, [r.choice([20000, r.randint(20000, 90000)]) for _ in range(40)])


def test_vary_0(): run(1, "vary", 0)
def test_vary_7(): run(2, "vary", 7)
def test_vary_14(): run(3, "vary", 14)
def test_vary_20(): run(4, "vary", 20)
def test_shortest(): run(11, "min", 7)
def test_longest(): run(12, "max", 14)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--mode", choices=("vary", "min", "max"), default="vary")
    parser.add_argument("--phase", type=int, default=0)
    a = parser.parse_args()
    test_my_reading_of_the_sheet()
    got = run(a.seed, a.mode, a.phase)
    print("PASS seed %d %s phase %d: %d right answers, %d silences" % (
        a.seed, a.mode, a.phase, len(got) - got.count(None), got.count(None)))
