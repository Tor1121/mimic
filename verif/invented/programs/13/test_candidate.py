"""Snowcap: a requester and a checker written from the sheet, and the runs for candidate.py.

    python3 test_candidate.py                      worked exchange, then vary, min and max (40 requests each)
    python3 test_candidate.py --deep               every group of tests below, several phases
    python3 test_candidate.py --only vary --seed 7 --phase 14
    INVENTED_VERILOG=1 python3 test_candidate.py   the chip's Verilog runs along

It finds play.py through MIMIC (the repository's directory), or in one of the usual places.
"""
import argparse
import os
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
for root in filter(None, (os.environ.get("MIMIC"), HERE / "mimic", HERE.parent / "mimic",
                          HERE.parent / "repo/mimic", Path.cwd())):
    if (Path(root) / "verif/invented/play.py").is_file():
        sys.path.insert(0, str(Path(root) / "verif/invented"))
        break
from play import play  # noqa: E402

A, B, C, ALL = 1, 2, 4, 7
QUIET = 20000


# ---------------------------------------------------------------- the sheet
def check(x):
    return (sum((a | 1) * (j + 3) for j, a in enumerate(x)) ^ x[-1]) % 256


def operate(state, x):
    s, y = list(state), []
    for a in x:
        y.append(a ^ s.pop(0))
        s.append(a)
    return s, y


def body(coded, d):
    """The runs between leader and seal as (mask, k)."""
    runs = [(0, 1)]
    for byte in coded:
        for i, v in enumerate((byte >> 4, byte & 15)):
            runs += [(1 + (v & 3), 1), (7, 1 + v // 4), (0, 1 + (i ^ d))]
    return runs


def frame(coded, pick, d=0, leader=None):
    h = 8 + d
    length = leader or pick(650 * h, 691 * h - 1)
    u = length // h
    return [(A, length)] + [(m, pick(k * u, k * u + 150)) for m, k in body(coded, d) + [(C, 12)]]


def decode(runs, d):
    """The payload of a frame that keeps every rule, or None."""
    h = 8 + d
    if len(runs) < 3 or runs[0][0] != A or not 650 * h <= runs[0][1] <= 691 * h - 1:
        return None
    u = runs[0][1] // h

    def is_k(run, mask, k):
        return run[0] == mask and k * u <= run[1] <= k * u + 150
    if not is_k(runs[1], 0, 1) or not is_k(runs[-1], C, 12) or (len(runs) - 3) % 6:
        return None
    coded, groups = [], runs[2:-1]
    for j in range(0, len(groups), 3):
        i = j // 3 % 2
        low = [m for m in (1, 2, 3, 4) if is_k(groups[j], m, 1)]
        high = [k for k in (1, 2, 3, 4) if is_k(groups[j + 1], ALL, k)]
        if not low or not high or not is_k(groups[j + 2], 0, 1 + (i ^ d)):
            return None
        v = low[0] - 1 + 4 * (high[0] - 1)
        if i:
            coded[-1] = coded[-1] << 4 | v
        else:
            coded.append(v)
    x = coded[1:]
    return x if 1 <= len(x) <= 32 and check(x) == coded[0] else None


# ---------------------------------------------------------------- what is sent
class Requester:
    """Sends each (runs, idle before it) once the wires have been high for that long."""

    def __init__(self, messages):
        self.messages = list(messages)
        self.queue, self.own, self.sent = [], 0, []
        self.low, self.at = 0, 0

    def step(self, now, changes, wake):
        for wire, level in changes.items():
            bit = 1 << "ABC".index(wire)
            self.low = self.low & ~bit if level else self.low | bit
        if changes:
            self.at = now
        drive = {}
        if wake and not self.queue and self.messages and not self.low \
                and now >= self.at + self.messages[0][1]:
            runs, _ = self.messages.pop(0)
            t = now
            for mask, length in runs:
                self.queue.append((t, mask))
                t += length
            self.queue.append((t, 0))
            self.sent.append((now, t))
        if wake and self.queue and self.queue[0][0] == now:
            _, new = self.queue.pop(0)
            drive = {w: 0 if new >> i & 1 else None for i, w in enumerate("ABC") if (new ^ self.own) >> i & 1}
            self.own = new
        if self.queue:
            return drive, self.queue[0][0]
        if self.messages and not self.low and not (drive and self.own == 0):
            return drive, max(now + 1, self.at + self.messages[0][1])
        return drive, None


def judge(trace, end, sent, expected):
    """Every answer, bit and time, from the wires alone. Returns a list of complaints."""
    wrong, low, last, runs = [], 0, 0, []
    pins = {}
    for now, changes in trace:
        for wire, level in changes.items():
            if now - pins.get(wire, -250) < 250:
                wrong.append("%s changes twice within 250 ns at %d" % (wire, now))
            pins[wire] = now
        runs.append((last, low, now - last))
        for wire, level in changes.items():
            bit = 1 << "ABC".index(wire)
            low = low & ~bit if level else low | bit
        last = now
    if low:
        wrong.append("a wire stays low")
    for i, ((start, stop), y) in enumerate(zip(sent, expected)):
        until = sent[i + 1][0] if i + 1 < len(sent) else end + 1
        after = [r for r in runs if stop <= r[0] and r[0] + r[2] <= until]
        if i + 1 < len(sent) and after:
            after = after[:-1]              # the idle time before the next request
        if y is None:
            if after:
                wrong.append("message %d at %d: expected silence" % (i, start))
            continue
        if not after:
            wrong.append("message %d at %d: no answer" % (i, start))
            continue
        delay = after[0][2]
        if after[0][1] or not 4000 <= delay <= 12000:
            wrong.append("message %d at %d: the answer starts after %d ns" % (i, start, delay))
        got = decode([(m, t) for _, m, t in after[1:]], 1)
        if got != y:
            wrong.append("message %d at %d: answered %s, not %s" % (i, start, got, y))
    return wrong


# ---------------------------------------------------------------- groups of tests
def picker(mode, rng):
    return {"min": min, "max": max, "vary": rng.randint}[mode]


def off_limits(rng, u, ks, near=True):
    """A length at least 100 ns outside k units for every k that means something here."""
    legal = [(k * u, k * u + 150) for k in ks]
    while True:
        lo, hi = rng.choice(legal)
        d = rng.choice((lo - 100, hi + 100)) if near else rng.randint(270, hi + 900)
        if d >= 250 and all(d <= a - 100 or d >= b + 100 for a, b in legal):
            return d


def damaged(rng, x, pick, kind):
    coded = [check(x)] + x
    if kind == "check":
        j = rng.randrange(len(coded)) if rng.random() < .5 else 0
        coded[j] ^= 1 << rng.randrange(8)
        if check(coded[1:]) == coded[0]:
            coded[0] ^= 1
        return frame(coded, pick)
    runs = frame(coded, pick)
    u = runs[0][1] // 8
    if kind == "unknown":
        runs[0] = rng.choice([(A, 5100), (A, 5627), (A, rng.randint(5850, 6218)), (A, rng.randint(300, 5100)),
                              (A, rng.randint(5627, 12000)), (B, runs[0][1]), (C, runs[0][1]), (A | B, runs[0][1]),
                              (ALL, runs[0][1])])
    elif kind == "short":                   # breaks off from a mask
        cut = rng.randrange(1, len(runs))
        while not runs[cut - 1][0]:
            cut -= 1
        return runs[:cut]
    elif kind == "timing":
        j = rng.randrange(1, len(runs) - 1)
        mask, _ = runs[j]
        # A gap may also have the length of the other gap, which is just as wrong.
        ks = {0: (1, 2), 7: (1, 2, 3, 4)}.get(mask, (1,))
        runs[j] = (mask, off_limits(rng, u, ks, rng.random() < .7))
    elif kind == "gap":                     # one unit in place of two, or two in place of one
        j = rng.choice([j for j in range(1, len(runs)) if runs[j][0] == 0])
        k = 2 if runs[j][1] < 1000 else 1
        runs[j] = (0, pick(k * u, k * u + 150))
    elif kind == "seal":
        runs[-1] = rng.choice([(C, 12 * u - 100), (C, 12 * u + 250), (C, 7700), (C, 8530), (C, rng.randint(1000, 7700)),
                               (C, rng.randint(8530, 25000)), (A, runs[-1][1]), (B | C, runs[-1][1]), (B, runs[-1][1])])
    elif kind == "pulse":                   # the seal is right but for a pulse
        first = rng.randint(1100, 6000)
        rest = runs[-1][1] - first - 300
        runs[-1:] = [(C, first), (rng.choice((0, A | C, B | C)), 300), (C, rest)]
    elif kind == "half":                    # the seal after half a byte
        runs = runs[:-4] + runs[-1:]
    elif kind == "mask":                    # masks no group has
        j = rng.choice([j for j in range(2, len(runs) - 1) if runs[j][0] not in (0, 7)])
        runs[j] = (rng.choice((5, 6)), runs[j][1])
    elif kind == "count":                   # no payload, or one byte too many
        coded = [rng.randrange(256)] if rng.random() < .5 else (lambda z: [check(z)] + z)(rng.choices(range(256), k=33))
        return frame(coded, pick)
    elif kind == "order":                   # a group without its first or second mask, or a mask changed on the way
        j = rng.choice([j for j in range(2, len(runs) - 1) if runs[j][0] == 7])
        how = rng.randrange(6)
        if how == 0:
            del runs[j]
        elif how == 1:
            del runs[j - 1]
        elif how == 2:
            runs.insert(j, (0, pick(u, u + 150)))
        elif how == 3:
            runs[j - 1:j] = [(A, 300), (B, 400)]
        elif how == 4:                      # as long as two units, but the end is not mask 7
            runs[j:j + 1] = [(7, u + 20), (rng.choice((A, C, A | B)), u + 60)]
        else:
            runs[j - 1] = (C, rng.randint(2 * u, 11 * u))
    elif kind == "idle":                    # it stops while all wires are high
        cut = rng.choice([j for j in range(1, len(runs)) if runs[j][0] == 0])
        return runs[:cut]
    elif kind == "stuck":
        return runs[:-1] + [(rng.choice((A, C, ALL)), rng.choice((21000, 40000, 5300 + QUIET)))]
    return runs


COMMON = "check", "unknown", "short", "timing"
KINDS = COMMON + ("gap", "seal", "half", "mask", "count", "order", "idle", "stuck", "pulse")


def payload(rng, n):
    return [rng.randrange(256) for _ in range(n)]


def mixture(seed, mode, kinds=COMMON, count=40):
    """Like the announced test: 40 requests, 12 of them damaged, the state is kept."""
    rng = random.Random(seed)
    pick = picker(mode, random.Random(seed ^ 0x5A5A))
    slots = dict(zip(rng.sample(range(2, count), count * 3 // 10), list(kinds) * count))
    for i in range(count):
        n = {0: 1, 1: 2, 3: 32, 6: 32, 12: 16}.get(i, rng.randint(1, 8))
        idle = QUIET if mode != "vary" or rng.random() < .7 else rng.randint(QUIET, 90000)
        x = payload(rng, n)
        if i in slots:
            yield damaged(rng, x, pick, slots[i]), idle, None
        else:
            yield frame([check(x)] + x, pick), idle, x


def fastest(seed):
    """The shortest frames there are, at full length: the processor has 218 clocks for a byte."""
    rng = random.Random(seed)
    for i in range(6):
        x = [16 * rng.randrange(4) + rng.randrange(4) for _ in range(32)]
        yield frame([check(x)] + x, min), QUIET, x
    for x in ([0] * 32, [255] * 32, [3] * 31 + [255]):
        yield frame([check(x)] + x, min), QUIET, x
    x = [255] * 32
    yield frame([check(x)] + x, max), QUIET, x


def leaders(seed):
    """Every leader length, each with short, long and mixed runs."""
    rng = random.Random(seed)
    for length in range(5200, 5528, 3):
        x = [rng.choice((0x4F, 0xF4, 0x1B, 0xC6, rng.randrange(256))) for _ in range(2)]
        yield frame([check(x)] + x, picker(rng.choice(("min", "max", "vary")), rng), 0, length), QUIET, x


def every_kind(seed):
    """Each kind of damage, always followed at once by a good message."""
    rng = random.Random(seed)
    for kind in KINDS * 3:
        pick = picker(rng.choice(("min", "max", "vary")), rng)
        yield damaged(rng, payload(rng, rng.randint(1, 5)), pick, kind), QUIET, None
        x = payload(rng, rng.randint(1, 3))
        yield frame([check(x)] + x, pick), QUIET, x


def limits(seed):
    """Runs exactly 100 ns outside their limit, for all leaders, between good messages."""
    rng = random.Random(seed)
    for i in range(80):
        x = payload(rng, 2)
        length = rng.randint(5200, 5527)
        runs = frame([check(x)] + x, rng.randint, 0, length)
        u = length // 8
        if i % 8 == 7:
            yield runs, QUIET, x
            continue
        j = rng.randrange(1, len(runs))
        mask = runs[j][0]
        if j == len(runs) - 1:
            runs[j] = (mask, rng.choice((12 * u - 100, 12 * u + 250)))
        else:
            runs[j] = (mask, off_limits(rng, u, {0: (1, 2), 7: (1, 2, 3, 4)}.get(mask, (1,))))
        yield runs, QUIET, None


def prefixes(seed):
    """A complete message, but in place of the seal comes a wrong run, more groups and only then the seal."""
    rng = random.Random(seed)
    for _ in range(12):
        x = payload(rng, 2)
        runs = frame([check(x)] + x, rng.randint)
        u = runs[0][1] // 8
        wrong = rng.choice([[(C, rng.randint(1250, 6000)), (0, 2 * u)], [(A, 1400), (7, u), (0, u)],
                            [(C, 1400), (7, 2 * u), (0, u), (A, u), (7, u), (0, 2 * u)],
                            [(A, u), (7, u + 20), (B, u + 60), (0, u)],
                            [(A, u), (7, u + 20), (B, u + 60), (0, 2 * u)]])
        yield runs[:-1] + wrong + runs[-1:], QUIET, None
        yield runs, QUIET, x


def pulses(seed):
    """The seal has the right length, but another wire falls for 250 ns or all are high for that long."""
    rng = random.Random(seed)
    for i in range(48):
        x = payload(rng, 1)
        runs = frame([check(x)] + x, rng.randint)
        first = rng.randint(950, 1900) if i % 3 else rng.randint(1900, 7000)
        rest = runs[-1][1] - first - 250
        runs[-1:] = [(C, first), (rng.choice((0, A | C, B | C, ALL)), 250), (C, rest)]
        yield runs, QUIET, None


def rearming(seed):
    """19,900 ns of idle do not rearm the device, 20,000 ns do."""
    rng = random.Random(seed)
    for _ in range(10):
        x = payload(rng, 1)
        yield frame([check(x)] + x, rng.randint), rng.choice((QUIET, QUIET + 1, QUIET + 13, 39_950, 40_000, 40_020)), x
        x = payload(rng, 2)
        yield frame([check(x)] + x, rng.randint), rng.choice((19_900, 19_890, 13_000)), None


def run(messages, phase=0, candidate=HERE / "candidate.py", engine=play):
    """The complaints about one run of `messages` = (runs, idle before, payload or None)."""
    messages = list(messages)
    state, expected = [12, 34, 56], []
    for _, _, x in messages:
        if x is None:
            expected.append(None)
        else:
            state, y = operate(state, x)
            expected.append(y)
    requester = Requester((runs, idle) for runs, idle, _ in messages)
    trace, end = engine(requester, candidate, "ABC", phase=phase)
    wrong = judge(trace, end, requester.sent, expected)
    if len(requester.sent) != len(messages):
        wrong.append("only %d of %d messages were sent" % (len(requester.sent), len(messages)))
    return wrong, len(messages), sum(y is not None for y in expected)


def worked():
    """The printed exchange: the requester's own edges must be those of the sheet."""
    x = [0x35, 0xCA]
    printed = [int(p.split("/")[0]) for p in """20000/A 25200/- 25850/A 26500/ABC 27150/- 27800/B 28450/ABC
        29100/- 30400/C 31050/ABC 31700/- 32350/B 33000/ABC 34300/- 35600/A 36250/ABC 38850/- 39500/AB
        40150/ABC 42100/- 43400/C 51200/-""".split()]
    runs = frame([check(x)] + x, min)
    times = [20000]
    for _, length in runs:
        times.append(times[-1] + length)
    assert times == printed and [check(x)] + x == [0x01, 0x35, 0xCA]
    assert operate([12, 34, 56], x) == ([56, 53, 202], [0x39, 0xE8]) and check([0x39, 0xE8]) == 0xA7
    answer = frame([0xA7, 0x39, 0xE8], min, 1)
    assert sum(t for _, t in answer) == 89650 - 55200 and decode(answer, 1) == [0x39, 0xE8]
    yield runs, QUIET, x


GROUPS = {
    "worked": lambda seed: worked(),
    "vary": lambda seed: mixture(seed, "vary"),
    "min": lambda seed: mixture(seed, "min"),
    "max": lambda seed: mixture(seed, "max"),
    "all kinds": lambda seed: mixture(seed, "vary", KINDS),
    "fastest": fastest, "leaders": leaders, "each kind": every_kind, "limits": limits,
    "prefixes": prefixes, "pulses": pulses, "rearming": rearming,
}
PLAIN = "worked", "vary", "min", "max"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--deep", action="store_true")
    parser.add_argument("--only", choices=GROUPS, action="append")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--phase", type=int, action="append")
    a = parser.parse_args()
    bad = 0
    for i, name in enumerate(a.only or (GROUPS if a.deep else PLAIN)):
        for phase in a.phase or ((0, 7, 14, 20) if a.deep else ((0, 7, 14, 20)[i % 4],)):
            wrong, messages, answers = run(GROUPS[name](a.seed), phase)
            bad += bool(wrong)
            print("FAIL" if wrong else "PASS", name, "seed", a.seed, "phase", phase,
                  "%d messages, %d answers" % (messages, answers), flush=True)
            for line in wrong[:10]:
                print("    ", line)
    return int(bool(bad))


if __name__ == "__main__":
    sys.exit(main())
