"""The writer's own test of program 02, Sandglass.

    python3 -m pytest -q test_candidate.py              about 20 minutes
    python3 test_candidate.py --mode min --seed 7 --phase 14        one run of 40 requests

It needs the repository: set MIMIC to its directory, or keep this file below it or next to it.
INVENTED_VERILOG=1 runs the chip's Verilog as well (after `make -C verif/replay`).

The requester below is written from the sheet. It is a wire endpoint: it knows the levels and the time
and nothing about the chip. `judge` looks only at the recording: every frame is cut out of it, every
request is decoded by the rules of the sheet, and the answer has to be what the sheet asks for.
"""
import argparse
import os
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent


def repository():
    places = [Path(os.environ["MIMIC"])] if "MIMIC" in os.environ else []
    places += [p for up in (HERE, *HERE.parents) for p in (up, up / "mimic")]
    for p in places:
        if (p / "verif/invented/play.py").is_file():
            return p.resolve()
    raise SystemExit("set MIMIC to the directory of the repository")


sys.path.insert(0, str(repository() / "verif/invented"))
from play import play  # noqa: E402

CANDIDATE = HERE / "candidate.py"
IDLE = 50_000
A, B = 1, 2         # masks: which pins are low


# ---- the sheet ------------------------------------------------------------------------------------

def check(x):
    return (x[0] + 3 * x[-1] + sum(x)) % 256


def operation(x):
    return [255 - a for a in x[::-1]]


def runs(coded, leader, extra, mask=A, h=8):
    """A frame as [mask, ns] in time order. extra() is 0 to 300 ns."""
    u = leader // h
    frame = [[mask, leader], [0, 2 * u + extra()]]
    for byte in coded:
        for i in range(7, -1, -1):
            v = byte >> i & 1
            frame += [[mask, u + extra()], [0, (2 + v * 3) * u + extra()]]
    return frame + [[mask, 12 * u + extra()]]


def decode(frame, mask=A, h=8):
    """The payload of a frame that is right in every run, or None."""
    if len(frame) < 4 or frame[0][0] != mask or not 1100 * h <= frame[0][1] <= 1169 * h - 1:
        return None
    u = frame[0][1] // h

    def right(run, m, k):
        return run[0] == m and k * u <= run[1] <= k * u + 300
    if not right(frame[1], 0, 2) or not right(frame[-1], mask, 12):
        return None
    body, bits = frame[2:-1], []
    if len(body) % 16:
        return None
    for low, high in zip(body[::2], body[1::2]):
        if not right(low, mask, 1) or not (right(high, 0, 2) or right(high, 0, 5)):
            return None
        bits.append(int(right(high, 0, 5)))
    coded = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    if not 2 <= len(coded) <= 33 or check(coded[1:]) != coded[0]:
        return None
    return coded[1:]


# ---- the requester ---------------------------------------------------------------------------------

class Requester:
    """Sends the frames in `cases`. Each begins `pause()` ns after the last edge on any wire."""

    def __init__(self, cases, pause=lambda: IDLE):
        self.cases, self.pause = list(cases), pause
        self.queue = []                     # (ns, mask) still to come
        self.level = {"A": 1, "B": 1}
        self.next = IDLE

    def step(self, now, changes, wake):
        self.level.update(changes)
        drive = {}
        if wake and self.next == now:
            if not self.queue:
                t = now
                for mask, ns in self.cases.pop(0):
                    self.queue.append((t, mask))
                    t += ns
                self.queue.append((t, 0))
            _, mask = self.queue.pop(0)
            drive = {"A": 0 if mask & A else None, "B": 0 if mask & B else None}
            self.next = self.queue[0][0] if self.queue else None
        elif changes and not self.queue:    # the last edge, or one of the answer
            self.next = now + self.pause() if self.cases and all(self.level.values()) else None
        if not wake and not self.queue and self.cases and self.next is None and all(self.level.values()):
            self.next = now + self.pause()
        return drive, self.next


# ---- the judge -------------------------------------------------------------------------------------

def frames(trace):
    """The recording as frames: lists of (mask, ns), split at IDLE."""
    mask, last, now, found = 0, 0, [], []
    seen = {}
    for t, changes in trace:
        for wire, level in changes.items():
            assert t - seen.get(wire, -250) >= 250, "%s changes too soon at %d" % (wire, t)
            seen[wire] = t
        if mask == 0 and t - last >= IDLE:
            if now:
                found.append(now)
            now = []
        else:
            now.append((mask, t - last))
        for wire, level in changes.items():
            bit = A if wire == "A" else B
            mask = mask & ~bit if level else mask | bit
        last = t
    assert mask == 0
    return found + [now]


def judge(trace, sent):
    """Every request in `sent` was seen, and each has the answer or the silence that the sheet asks for."""
    found = frames(trace)
    assert len(found) == len(sent), "%d frames for %d requests" % (len(found), len(sent))
    answers = []
    for number, (seen, spans) in enumerate(zip(found, sent), 1):
        request, rest = seen[:len(spans)], seen[len(spans):]
        assert [list(r) for r in request] == [list(s) for s in spans], "request %d is disturbed" % number
        x = decode(request)
        if x is None:
            assert not rest, "request %d: an answer to a damaged request" % number
            answers.append(None)
            continue
        assert rest, "request %d: no answer" % number
        assert rest[0][0] == 0 and 12_000 <= rest[0][1] <= 30_000, "request %d: turn %s" % (number, rest[0])
        y = decode(rest[1:], B, 9)
        assert y == operation(x), "request %d: %s" % (number, y)
        answers.append(y)
    return answers


def talk(sent, phase=0, pause=lambda: IDLE):
    trace, _ = play(Requester(sent, pause), CANDIDATE, "AB", phase)
    return judge(trace, sent)


# ---- what to send ----------------------------------------------------------------------------------

def picker(rnd, mode):
    return {"min": lambda a, b: a, "max": lambda a, b: b, "vary": rnd.randint,
            "ends": lambda a, b: rnd.choice((a, b))}[mode]


def damaged(rnd, kind, x, pick):
    """One damaged request. Every fault is at least 100 ns outside, as INTERFACE.txt promises."""
    leader = pick(8800, 9351)
    u, extra = leader // 8, lambda: pick(0, 300)
    coded = [check(x)] + x
    frame = runs(coded, leader, extra)

    def outside(i, k, d=100):
        frame[i][1] = rnd.choice((k * u - d, k * u + 300 + d))
    ones = [i for i in range(3, len(frame) - 1, 2) if frame[i][1] > 4000]
    zeros = [i for i in range(3, len(frame) - 1, 2) if frame[i][1] < 4000]
    if kind == "check":
        coded[0] ^= 1 << rnd.randrange(8)
        return runs(coded, leader, extra)
    if kind == "unknown":           # the leader of nobody, or of an answer, and the frame that fits to it
        wrong = rnd.choice((8700, 9451, 9900, 10520, rnd.randint(5000, 8700), rnd.randint(9451, 14000)))
        return runs(coded, wrong, extra)
    if kind == "answer":            # an answer, but on the wire of the request
        return runs(coded, pick(9900, 10520), extra, h=9)
    if kind == "short":             # breaks off after a low
        return frame[:2 * rnd.randrange(len(frame) // 2) + 1]
    if kind == "low":
        outside(rnd.randrange(2, len(frame) - 1, 2), 1)
    if kind == "first low":
        outside(2, 1)
    if kind == "gap":
        outside(1, 2)
    if kind == "zero":
        outside(rnd.choice(zeros or [1]), 2)
    if kind == "one":
        outside(*(rnd.choice(ones), 5) if ones else (1, 2))
    if kind == "seal":
        outside(-1, 12, 200)
    if kind == "bit less":
        del frame[-3:-1]
    if kind == "bit more":
        frame[-1:-1] = [[A, u], [0, 2 * u]]
    if kind == "no byte":
        return frame[:2] + frame[-1:]
    if kind == "one byte":
        return runs(coded[:1], leader, extra)
    if kind == "33 bytes":
        x = [rnd.randrange(256) for _ in range(33)]
        return runs([check(x)] + x, leader, extra)
    if kind == "wrong wire":
        return [[B if m else 0, t] for m, t in frame]
    if kind == "both wires":
        frame[2 * rnd.randrange(len(frame) // 2)][0] = A | B
    if kind == "noise":
        return [[A * (1 - i % 2), rnd.randint(250, 4000)] for i in range(2 * rnd.randrange(12) + 1)]
    return frame


KINDS = ("check unknown answer short low zero one seal gap".split()
         + ["first low", "bit less", "bit more", "no byte", "one byte", "33 bytes", "wrong wire", "both wires", "noise"])


def forty(seed, mode):
    """28 good requests, from 1 to 32 bytes, and 12 damaged ones."""
    rnd = random.Random(seed)
    pick = picker(random.Random(seed + 1), mode)
    lengths = [1, 2, 32, 16, 8, 3, 32, 1] + [rnd.randint(1, 7) for _ in range(20)]
    sent = []
    for n in lengths:
        x = [rnd.randrange(256) for _ in range(n)]
        leader = pick(8800, 9351)
        sent.append(runs([check(x)] + x, leader, lambda: pick(0, 300)))
    for kind in ("check", "unknown", "short", "first low") * 3:
        x = [rnd.randrange(256) for _ in range(rnd.randint(1, 7))]
        bad = damaged(rnd, kind, x, pick)
        sent.insert(rnd.randrange(1, len(sent)), bad)
    return sent


def run(seed, mode, phase):
    sent = forty(seed, mode)
    want = [decode(s) for s in sent]
    assert want.count(None) == 12
    answers = talk(sent, phase)
    assert answers == [x and operation(x) for x in want]
    return answers


# ---- the tests -------------------------------------------------------------------------------------

REQUEST = """50000/A 58800/- 61000/A 62100/- 67600/A 68700/- 70900/A 72000/- 74200/A 75300/- 80800/A 81900/-
84100/A 85200/- 87400/A 88500/- 94000/A 95100/- 97300/A 98400/- 100600/A 101700/- 103900/A 105000/- 110500/A
111600/- 117100/A 118200/- 120400/A 121500/- 127000/A 128100/- 130300/A 131400/- 136900/A 138000/- 143500/A
144600/- 150100/A 151200/- 153400/A 154500/- 156700/A 157800/- 163300/A 164400/- 166600/A 167700/- 173200/A
174300/- 176500/A 189700/-"""

ANSWER = """201700/B 211600/- 213800/B 214900/- 220400/B 221500/- 223700/B 224800/- 227000/B 228100/- 233600/B 234700/-
236900/B 238000/- 240200/B 241300/- 246800/B 247900/- 250100/B 251200/- 253400/B 254500/- 256700/B 257800/-
263300/B 264400/- 269900/B 271000/- 273200/B 274300/- 279800/B 280900/- 283100/B 284200/- 289700/B 290800/-
296300/B 297400/- 302900/B 304000/- 306200/B 307300/- 309500/B 310600/- 316100/B 317200/- 319400/B 320500/-
326000/B 327100/- 329300/B 342500/-"""


def printed(text):
    edges = [(int(t), {"A": A, "B": B, "-": 0}[p]) for t, p in (e.split("/") for e in text.split())]
    return [[m, t2 - t] for (t, m), (t2, _) in zip(edges, edges[1:])]


def test_the_worked_exchange():
    assert decode(printed(ANSWER), B, 9) == [0x35, 0xCA]
    spans = printed(REQUEST)
    assert spans == runs([0x92, 0x35, 0xCA], 8800, lambda: 0)       # this file reads the sheet as it is meant
    assert decode(spans) == [0x35, 0xCA]
    assert talk([spans]) == [[0x35, 0xCA]]


def test_vary_1():
    run(1, "vary", 0)


def test_vary_2():
    run(2, "vary", 7)


def test_vary_3():
    run(3, "vary", 14)


def test_all_times_at_their_shortest():
    run(4, "min", 20)


def test_all_times_at_their_longest():
    run(5, "max", 7)


def test_every_damage_and_a_good_request_after_it():
    rnd = random.Random(6)
    sent = []
    for mode in ("min", "max", "ends"):
        pick = picker(rnd, mode)
        for kind in KINDS:
            x = [rnd.randrange(256) for _ in range(rnd.randint(1, 4))]
            sent.append(damaged(rnd, kind, x, pick))
            assert decode(sent[-1]) is None, kind
            x = [rnd.randrange(256) for _ in range(rnd.randint(1, 2))]
            sent.append(runs([check(x)] + x, pick(8800, 9351), lambda: pick(0, 300)))
    answers = talk(sent, 14)
    assert answers.count(None) == len(sent) // 2


def test_the_limits_of_every_leader():
    """The limits move with the leader. Every fifth one, the runs at both ends, and then 100 ns outside."""
    rnd = random.Random(7)
    sent, good = [], 0
    for leader in range(8800, 9352, 19):
        pick = picker(rnd, "ends")
        x = [rnd.randrange(256)]
        sent.append(runs([check(x)] + x, leader, lambda: pick(0, 300)))
        good += 1
        kind = ("low", "gap", "one", "zero")[good % 4]
        sent.append(damaged(rnd, kind, [0x5A], lambda a, b: leader if a == 8800 else rnd.choice((a, b))))
    assert talk(sent, 3, lambda: IDLE + rnd.randrange(21)).count(None) == len(sent) - good


def test_long_and_fast():
    """32 bytes with few ones are the shortest in time and still the most to add up."""
    sent = []
    for byte in (0x00, 0x80, 0xC0, 0xE0, 0xFF):
        x = [byte] * 32
        sent.append(runs([check(x)] + x, 8800, lambda: 0))
    assert None not in talk(sent, 0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("vary", "min", "max", "ends"), default="vary")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--phase", type=int, default=0)
    a = parser.parse_args()
    print("PASS", a.mode, a.seed, a.phase, len(run(a.seed, a.mode, a.phase)), "requests")
