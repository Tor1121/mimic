"""My own test of candidate.py, written from sheet 06 (Puffin) and INTERFACE.txt alone.

    python3 test_candidate.py [NAME ...] [--repo MIMIC] [--jobs N] [--phase NS ...]
    pytest test_candidate.py            (with MIMIC in the environment, or run inside the repository)

It needs verif/invented/play.py of the repository: give its path with --repo or MIMIC, or put this
file anywhere inside the repository. INVENTED_VERILOG=1 also runs the chip's Verilog. Every trial
is one power-up, a list of messages, and an independent judge that sees nothing but the wires.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import os
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
CANDIDATE = HERE / "candidate.py"
IDLE = 50_000
REQUEST, ANSWER = 0, 1
SPAN = {k: (1100 * k, 1100 * k + 300) for k in (1, 2, 8, 9, 12)}


def find_play():
    places = [Path(os.environ["MIMIC"])] if "MIMIC" in os.environ else []
    places += [d for base in (HERE, Path.cwd()) for d in (base, *base.parents)]
    for place in places:
        for folder in (place / "verif" / "invented", place / "mimic" / "verif" / "invented"):
            if (folder / "play.py").is_file():
                sys.path.insert(0, str(folder))
                from play import play
                return play
    raise SystemExit("verif/invented/play.py not found: give the repository with --repo or MIMIC")


# ---------------------------------------------------------------- the sheet
def check_byte(x):
    return (sum(bin(a).count("1") for a in x) + max(x)) % 256


def operation(x):
    return [sum(x) % 256, max(x)]


def runs(coded, d, pick):
    """(mask, ns) from the leader to the seal. Masks are the sheet's: bit 0 is A in a request, C in an answer."""
    out = [(1, pick(*SPAN[9 if d else 8])), (0, pick(*SPAN[1]))]
    for b in coded:
        for shift in (6, 4, 2, 0):
            v = b >> shift & 3
            out.append(([1, 2, 4, 7][v], pick(*SPAN[1 + (v == 3)])))
            out.append((0, pick(*SPAN[1])))
    return out + [(4, pick(*SPAN[12]))]


def frame(x, pick, d=REQUEST):
    return runs([*x, check_byte(x)], d, pick)


def read(spans, d):
    """The payload of a frame, or None. Every rule of the sheet, exactly."""
    def fits(ns, k):
        return SPAN[k][0] <= ns <= SPAN[k][1]
    if len(spans) < 3 or spans[0][0] != 1 or not fits(spans[0][1], 9 if d else 8):
        return None
    if spans[1][0] or not fits(spans[1][1], 1) or spans[-1][0] != 4 or not fits(spans[-1][1], 12):
        return None
    body = spans[2:-1]
    if len(body) % 8:
        return None
    coded, v = [], 0
    for i in range(0, len(body), 2):
        (mask, ns), (idle, rest) = body[i], body[i + 1]
        if mask not in (1, 2, 4, 7) or idle or not fits(rest, 1):
            return None
        digit = (1, 2, 4, 7).index(mask)
        if not fits(ns, 1 + (digit == 3)):
            return None
        v = v << 2 | digit
        if i % 8 == 6:
            coded.append(v & 255)
            v = 0
    if not 2 <= len(coded) <= 33 or check_byte(coded[:-1]) != coded[-1]:
        return None
    return coded[:-1]


# ---------------------------------------------------------------- the requester and the judge
class Requester:
    """Sends messages, each a list of (mask, ns). After each it waits for idle (50000 ns, or what
    `rest` says for the pause before a message), whatever the device does meanwhile."""

    def __init__(self, messages, rest=None):
        self.messages = messages
        self.rest = rest or {}
        self.level = 0                  # sunk wires, as seen
        self.sink = 0                   # sunk wires, my own
        self.number = 0
        self.queue = []
        self.next = self.rest.get(0, IDLE)
        self.sent = []                  # (start, end) of every message

    def step(self, now, changes, wake):
        drive = {}
        for wire, level in changes.items():
            bit = 1 << "ABC".index(wire)
            self.level = self.level & ~bit if level else self.level | bit
        if wake and now == self.next:
            if not self.queue:
                t = now
                for mask, ns in self.messages[self.number]:
                    self.queue.append((t, mask))
                    t += ns
                self.queue.append((t, 0))
                self.sent.append((now, t))
                self.number += 1
            _, mask = self.queue.pop(0)
            drive = {w: 0 if mask >> i & 1 else None for i, w in enumerate("ABC") if (mask ^ self.sink) >> i & 1}
            self.sink = mask
            self.next = self.queue[0][0] if self.queue else None
        if changes and not self.queue:
            more = self.number < len(self.messages) and not self.level
            self.next = now + self.rest.get(self.number, IDLE) if more else None
        return drive, self.next


def judge(messages, sent, trace, end):
    """What is wrong with the wires, as a list of texts, and the times to the answers."""
    wrong, delays = [], []
    edges, level = [], 0
    last = {}
    for now, changes in trace:
        for wire, value in changes.items():
            bit = 1 << "ABC".index(wire)
            level = level & ~bit if value else level | bit
            if now - last.get(wire, -IDLE) < 250:
                wrong.append("%d: %s moves too fast" % (now, wire))
            last[wire] = now
        edges.append((now, level))
    if level:
        wrong.append("the wires are not idle at the end")
    borders = [start for start, _ in sent] + [end + 1]
    for i, (message, (start, stop)) in enumerate(zip(messages, sent)):
        mine = [(t, m) for t, m in edges if start <= t < borders[i + 1]]
        t, wires, given = start, [], []
        for mask, ns in message:
            if not wires or wires[-1][1] != mask:
                wires.append((t, mask))
            t += ns
        wires.append((t, 0))
        given, mine = mine[:len(wires)], mine[len(wires):]
        if given != wires:
            wrong.append("message %d: the device sank a wire while it came" % i)
            continue
        x = read(message, REQUEST)
        if x is None:
            if mine:
                wrong.append("message %d: no silence" % i)
            continue
        if not mine:
            wrong.append("message %d %s: no answer" % (i, bytes(x).hex()))
            continue
        delay = mine[0][0] - stop
        delays.append(delay)
        if not 12000 <= delay <= 30000:
            wrong.append("message %d: the answer starts after %d ns" % (i, delay))
        turned = [int("{:03b}".format(m)[::-1], 2) for _, m in mine]
        spans = [(m, mine[j + 1][0] - mine[j][0]) for j, m in enumerate(turned[:-1])]
        y = read(spans, ANSWER) if turned[-1] == 0 else None
        if y != operation(x):
            wrong.append("message %d %s: answer %s, not %s" % (i, bytes(x).hex(), y, operation(x)))
    return wrong, delays


# ---------------------------------------------------------------- the trials
PICKS = {"min": min, "max": max}
GOOD = [0x35, 0xCA]


def forty(seed, mode="vary"):
    """40 requests of 1 to 32 bytes, 12 of them damaged: check, leader, end, one duration."""
    r = random.Random(seed)
    pick = PICKS.get(mode, r.randint)
    kinds = ["good"] * 40
    for place, kind in zip(r.sample(range(1, 40), 12), ("check", "leader", "short", "timing") * 3):
        kinds[place] = kind
    sizes = [1, 2, 32, 3, 4, 8, 16, 31] + [r.randint(1, 9) for _ in range(32)]
    messages = []
    for kind, n in zip(kinds, sizes):
        x = [r.randrange(256) for _ in range(n)]
        m = frame(x, pick)
        if kind == "check":
            m = runs([*x, check_byte(x) ^ 1 << r.randrange(8)], REQUEST, pick)
        elif kind == "leader":
            m[0] = (1, pick(*r.choice([(7700, 8000), (9900, 10200), (11000, 11300)])))
        elif kind == "short":
            m = m[:2 * r.randrange(1, len(m) // 2) + 1]     # let go from a mask, not from a pause
        elif kind == "timing":
            i = r.randrange(1, len(m))
            low, high = next(span for span in SPAN.values() if span[0] <= m[i][1] <= span[1])
            m[i] = (m[i][0], r.choice([low - 100, high + 100, low - 400, high + 400]))
        messages.append(m)
    return messages, {}


def limits(offset):
    """Every kind of run at its two limits, and 100 ns outside of them."""
    base = frame([0x1B], min)
    messages, rest = [], {}
    r = random.Random(offset)
    for i in (0, 1, 2, 4, 5, 6, 8, len(base) - 2, len(base) - 1):
        low, high = next(span for span in SPAN.values() if span[0] == base[i][1])
        for ns in (low - 100, low, high, high + 100):
            m = list(base)
            m[i] = (m[i][0], ns)
            rest[len(messages)] = IDLE + r.randrange(125)   # another place between the chip's clocks
            messages.append(m)
    return messages, rest


def broken():
    """Broken off after every run, or damaged in every way, and each time a good one 50000 ns later."""
    good, m = frame(GOOD, min), frame([0x1B, 0xE4], min)
    messages = []
    for i in range(1, len(m), 2):
        messages += [m[:i], good]
    late = m[:5] + [(0, 49_900)] + good                     # no new start after 49900 ns
    masks = [m[:4] + [(mask, m[4][1])] + m[5:] for mask in (1, 3, 5, 6, 7)]
    change = m[:8] + [(4, 600), (6, 600)] + m[9:]           # a second wire joins in
    straight = m[:3] + m[4:]                                # no pause between two groups
    glitch = m[:-1] + [(4, 6000), (0, 300), (4, 6900)]
    after = runs([1, 2, 99], REQUEST, min) + [(0, 20_000)] + good
    for bad in (late, *masks, change, straight, glitch, after, runs([], REQUEST, min), runs([0], REQUEST, min),
                runs([7], REQUEST, min), m[:-3] + m[-1:], frame([1] * 33, min), frame([255] * 34, min),
                frame([5] * 300, min), [(2, 60_000)], [(7, 300_000)], runs(GOOD + [0x0B], ANSWER, min)):
        messages += [bad, good]
    return messages, {}


def hardest():
    """32 bytes at full speed: the most work for each clock, and the longest and shortest calculations."""
    many = [[b] * 32 for b in (0x00, 0xAA, 0xEA, 0xE9, 0xFA, 0xFF, 0x80, 0x7F)]
    return [frame(x, pick) for x in [*many, [0], [255], [128, 128], [255, 1], list(range(224, 256))]
            for pick in (min, max)], {}


def every_byte(part):
    return [frame([b, 255 - b], min) for b in range(part, 256, 4)], {}


TRIALS = {"vary1": lambda: forty(1), "vary2": lambda: forty(2), "vary3": lambda: forty(3),
          "min": lambda: forty(4, "min"), "max": lambda: forty(5, "max"),
          "limits1": lambda: limits(1), "limits2": lambda: limits(2), "broken": broken, "hardest": hardest,
          **{"bytes%d" % i: (lambda i=i: every_byte(i)) for i in range(4)}}


def trial(name, phase=0):
    """(what is wrong, number of messages, number of answers, shortest and longest time to an answer)"""
    messages, rest = TRIALS[name]()
    requester = Requester(messages, rest)
    trace, end = find_play()(requester, CANDIDATE, "ABC", phase)
    wrong, delays = judge(messages, requester.sent, trace, end)
    if len(requester.sent) != len(messages):
        wrong.append("only %d messages were sent" % len(requester.sent))
    return wrong, len(messages), len(delays), min(delays, default=0), max(delays, default=0)


# ---------------------------------------------------------------- pytest
def pairs(text):
    """The sheet's own list: time/pins."""
    out = [(int(t), sum(1 << "ABC".index(p) for p in pins if p != "-"))
           for t, pins in (word.split("/") for word in text.split())]
    return [(mask, after - t) for (t, mask), (after, _) in zip(out, out[1:])]


def test_the_worked_exchange():
    """My reading of the sheet gives the two frames that the sheet prints."""
    request = pairs("""50000/A 58800/- 59900/A 61000/- 62100/ABC 64300/- 65400/B 66500/- 67600/B 68700/-
        69800/ABC 72000/- 73100/A 74200/- 75300/C 76400/- 77500/C 78600/- 79700/ABC 81900/- 83000/B 84100/-
        85200/A 86300/- 87400/C 88500/- 89600/C 102800/-""")
    answer = pairs("""114800/C 124700/- 125800/ABC 128000/- 129100/ABC 131300/- 132400/ABC 134600/-
        135700/ABC 137900/- 139000/ABC 141200/- 142300/C 143400/- 144500/A 145600/- 146700/A 147800/-
        148900/C 150000/- 151100/C 152200/- 153300/A 154400/- 155500/ABC 157700/- 158800/A 172000/-""")
    assert frame([0x35, 0xCA], min) == request
    assert operation([0x35, 0xCA]) == [0xFF, 0xCA]
    assert [(int("{:03b}".format(m)[::-1], 2), ns) for m, ns in frame([0xFF, 0xCA], min, ANSWER)] == answer
    assert read(request, REQUEST) == [0x35, 0xCA]


def pytest_generate_tests(metafunc):
    if "name" in metafunc.fixturenames:
        metafunc.parametrize("name", TRIALS)


def test_the_chip(name):
    assert trial(name)[0] == []


def work(job):
    return job, trial(*job)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo")
    parser.add_argument("--jobs", type=int, default=os.cpu_count())
    parser.add_argument("--phase", type=int, nargs="+", default=[0])
    parser.add_argument("names", nargs="*", metavar="NAME", help=" ".join(TRIALS))
    a = parser.parse_args()
    if a.repo:
        os.environ["MIMIC"] = str(Path(a.repo).resolve())
    test_the_worked_exchange()
    failed = 0
    with ProcessPoolExecutor(a.jobs) as pool:
        jobs = [(name, phase) for name in a.names or TRIALS for phase in a.phase]
        for (name, phase), (wrong, messages, answers, low, high) in pool.map(work, jobs):
            print("%s %s phase %d: %d messages, %d answers after %d to %d ns" % (
                "FAIL" if wrong else "PASS", name, phase, messages, answers, low, high), *wrong[:5], sep="\n    ", flush=True)
            failed += bool(wrong)
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()
