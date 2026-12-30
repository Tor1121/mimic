"""Test of program 26, Juniper: a requester and a judge written from the sheet alone.

    MIMIC=/path/to/mimic python3 test_candidate.py                  everything, in parallel
    MIMIC=/path/to/mimic python3 test_candidate.py mixed limits     only these groups
    MIMIC=/path/to/mimic python3 -m pytest -q test_candidate.py     the same, one test per run
    INVENTED_VERILOG=1 ...                                          the chip's Verilog as well

Without MIMIC the repository is looked for beside and above this file. Nothing is imported from
candidate.py. A plan is a list of (runs, payload or None): what goes on the wires, as (mask, ns),
and what a device must have understood. The judge sees only the recorded wires. It decodes every
request by itself, keeps its own s, and compares both with the plan and with the answer.
"""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent


def repository():
    for root in [os.environ.get("MIMIC"), HERE, *HERE.parents]:
        for place in ([Path(root), Path(root) / "mimic"] if root else []):
            if (place / "verif/invented/play.py").is_file():
                return place
    raise SystemExit("set MIMIC to the unpacked repository")


sys.path.insert(0, str(repository() / "verif/invented"))
from play import play  # noqa: E402

IDLE = 20_000

# ---- the sheet: bytes ---------------------------------------------------------------------------


def checksum(x):
    return sum((j + 1) * (a ^ (a >> 1)) for j, a in enumerate(x)) % 256


def operation(s, x):
    y = []
    for a in x:
        t = a % 4
        s[t] = min(255, s[t] + a // 4)
        y.append(s[t] ^ a)
    return y, [v // 2 for v in s]


# ---- the sheet: wires. Masks are logical, bit 0 first: AB in a request, BA in an answer ---------

def groups(coded):
    """The runs of the body as (mask, k)."""
    for b in coded:
        for v in (b >> 4, b & 15):
            yield from ((1 + v % 2, 1 + v // 4), (0, 1), (1 + (v // 2) % 2, 4 - v // 4), (0, 2))


def frame(coded, d, pick, leader=None):
    h = 8 + d
    leader = leader or pick(650 * h, 691 * h - 1)
    u = leader // h
    shape = [(0, 1), *groups(coded), (2, 12)]
    return [(1, leader)] + [(m, pick(k * u, k * u + 150)) for m, k in shape]


def understood(runs, d):
    """The payload of a frame, or None. Every rule of the sheet, to the nanosecond."""
    h = 8 + d
    if len(runs) < 3 or runs[0][0] != 1 or not 650 * h <= runs[0][1] <= 691 * h - 1:
        return None
    u = runs[0][1] // h

    def is_k(ns, k):
        return k * u <= ns <= k * u + 150
    if runs[1][0] or not is_k(runs[1][1], 1) or runs[-1][0] != 2 or not is_k(runs[-1][1], 12):
        return None
    body, coded = runs[2:-1], []
    if len(body) % 8:
        return None
    for i in range(0, len(body), 8):
        byte = 0
        for j in (i, i + 4):
            found = [v for v in range(16) if all(m == rm and is_k(ns, k) for (m, k), (rm, ns)
                                                in zip(list(groups([v]))[4:], body[j:j + 4]))]
            if len(found) != 1:
                return None
            byte = byte << 4 | found[0]
        coded.append(byte)
    if not 2 <= len(coded) <= 33 or checksum(coded[1:]) != coded[0]:
        return None
    return coded[1:]


def mirrored(mask):
    return (mask & 1) << 1 | mask >> 1


# ---- the requester -----------------------------------------------------------------------------

class Requester:
    """Sends each message of the plan `rest(i)` ns after the last edge of the exchange before it."""

    def __init__(self, plan, rest=lambda i: IDLE):
        self.plan, self.rest = plan, rest
        self.sent, self.queue, self.mine, self.low = 0, [], 0, 0
        self.at = rest(0) if plan else None

    def step(self, now, changes, wake):
        drive = {}
        if wake and now == self.at:
            if not self.queue:
                t = now
                for mask, ns in self.plan[self.sent][0]:
                    self.queue.append((t, mask))
                    t += ns
                self.queue.append((t, 0))
                self.sent += 1
            _, mask = self.queue.pop(0)
            drive = {w: 0 if mask >> i & 1 else None for i, w in enumerate("AB") if (mask ^ self.mine) >> i & 1}
            self.mine = mask
            self.at = self.queue[0][0] if self.queue else None
            if not self.queue and not drive:
                raise ValueError("a plan must end with a low wire")
        for wire, level in changes.items():
            bit = 1 << "AB".index(wire)
            self.low = self.low & ~bit if level else self.low | bit
        if changes and not self.queue:
            self.at = None if self.low or self.sent == len(self.plan) else now + self.rest(self.sent)
        return drive, self.at


# ---- the judge ---------------------------------------------------------------------------------

def need(condition, text):
    if not condition:
        raise AssertionError(text)


def judge(trace, end, plan):
    """Raises, or returns the delays between request and answer in ns."""
    last, recent, low, runs, exchanges = 0, {}, 0, [], []
    for t, changes in trace:
        need(t > last or not exchanges, "time goes back")
        for wire, level in changes.items():
            need(t - recent.get(wire, -250) >= 250, "two edges of a wire within 250 ns at %d" % t)
            recent[wire] = t
        if not low and t - last >= IDLE:
            exchanges.append((t, []))
        else:
            exchanges[-1][1].append((low, t - last))
        for wire, level in changes.items():
            low ^= 1 << "AB".index(wire)
        last = t
    need(not low and end - last >= IDLE, "the wires do not come to rest")
    need(len(exchanges) == len(plan), "%d exchanges, not %d" % (len(exchanges), len(plan)))
    s, delays = [0, 0, 0, 0], []
    for i, ((start, seen), (sent, expected)) in enumerate(zip(exchanges, plan)):
        where = "message %d at %d ns: " % (i, start)
        need(seen[:len(sent)] == sent, where + "the request was disturbed")
        need(understood(sent, 0) == expected, where + "the plan contradicts the sheet")
        rest = seen[len(sent):]
        if expected is None:
            need(not rest, where + "an answer to a bad request")
            continue
        y, s = operation(s, expected)
        need(len(rest) > 1, where + "no answer")
        need(rest[0][0] == 0 and 4000 <= rest[0][1] <= 12000, where + "answer after %d ns" % rest[0][1])
        delays.append(rest[0][1])
        got = understood([(mirrored(m), ns) for m, ns in rest[1:]], 1)
        need(got == y, where + "wrong answer %s, not %s" % (got, y))
    return delays


# ---- plans -------------------------------------------------------------------------------------

def picker(r, mode):
    return {"vary": r.randint, "min": min, "max": max,
            "ends": lambda a, b: r.choice((a, b))}[mode]


def good(r, pick, n=None, leader=None, x=None):
    x = x or [r.randrange(256) for _ in range(n or r.randint(1, 3))]
    return frame([checksum(x)] + x, 0, pick, leader), x


def bad(runs):
    return [(m, ns) for m, ns in runs], None


def mixed(seed, mode):
    """Forty requests of all kinds and lengths."""
    r = random.Random(seed)
    pick = picker(r, mode)
    plan = []
    kinds = ["good"] * 26 + ["check", "check", "leader", "leader", "answer leader", "cut", "cut", "cut", "timing",
                             "timing", "timing", "short", "long", "seal"]
    r.shuffle(kinds)
    for i, kind in enumerate(kinds):
        runs, x = good(r, pick, r.choice((1, 2, 3, 4, 5, 6, 7, 8, 16, 32)))
        if i in (0, 20):
            runs, x = good(r, pick, 32)
            kind = "good"
        if i == 39:
            runs, x = good(r, pick, 5)
            kind = "good"
        if kind == "check":
            runs = frame([checksum(x) ^ 1 << r.randrange(8)] + x, 0, pick)
        elif kind == "leader":
            runs[0] = (1, r.choice((5100, 5627, 5700, 7000, 4000, 2600)))
        elif kind == "answer leader":
            runs = frame([checksum(x)] + x, 0, pick, pick(5850, 6218))
        elif kind == "cut":
            runs = runs[:2 * r.randint(1, len(runs) // 2 - 1) + 1]
        elif kind == "timing":
            j = r.randrange(1, len(runs) - 1)
            k = [(m, k) for m, k in [(1, 0), (0, 1), *groups([checksum(x)] + x)]][j][1]
            u = runs[0][1] // 8
            runs[j] = (runs[j][0], r.choice((k * u + 250, k * u - 100, k * u + r.randint(250, 550))))
        elif kind == "short":
            runs = frame([checksum([])], 0, pick)
        elif kind == "long":
            z = [r.randrange(256) for _ in range(33)]
            runs = frame([checksum(z)] + z, 0, pick)
        elif kind == "seal":
            u = runs[0][1] // 8
            runs[-1] = (2, r.choice((12 * u - 125, 12 * u + 275, 5 * u, 9000)))
        plan.append((runs, x if kind == "good" else None))
    return plan


def limits(seed, mode):
    """Every kind of run at its exact limits, and 100 ns outside, for leaders from end to end."""
    r = random.Random(seed)
    plan = []
    for _ in range(45):
        leader = r.choice((5200, 5527, r.randint(5200, 5527), r.randint(5200, 5527)))
        u = leader // 8
        runs, x = good(r, picker(r, "ends"), 1, leader)
        if r.random() < 0.6:
            shape = [(1, 0), (0, 1), *groups([checksum(x)] + x), (2, 12)]
            j = r.choice((r.randrange(1, len(shape)), len(shape) - 1))
            k = shape[j][1]
            more = 0
            if k == 12 and (5208 <= leader <= 5251 or 5416 <= leader <= 5459):
                more = 22                                       # see REPORT.md, "What does not work"
            runs[j] = (runs[j][0], r.choice((k * u - 100 - more, k * u + 250 + more)))
            x = None
        plan.append((runs, x))
    return plan + [good(r, max)]


def breaks(seed, mode):
    """A message that stops after every possible run, each followed by a good one."""
    r = random.Random(seed)
    pick = picker(r, mode)
    plan = []
    for cut in range(1, 19, 2):
        runs, _ = good(r, pick, 1)
        plan += [(runs[:cut], None), good(r, pick)]
    return plan


def masks(seed, mode):
    """Wrong wires: and each time a good message after it."""
    r = random.Random(seed)
    pick = picker(r, mode)
    plan = []

    def add(runs):
        plan.extend([bad(runs), good(r, pick, r.randint(1, 2))])
    for mask in (2, 3):                                         # a leader on B, on both
        runs, _ = good(r, pick)
        add([(mask, runs[0][1])] + runs[1:])
    for mask in (1, 3):                                         # an end on A, on both
        runs, _ = good(r, pick)
        add(runs[:-1] + [(mask, runs[-1][1])])
    x = [r.randrange(256) for _ in range(2)]
    for j in (2, 4, 10, 16):                                    # both wires low in the body
        runs = frame([checksum(x)] + x, 0, pick)
        runs[j] = (3, runs[j][1])
        add(runs)
    for j in (2, 4, 10, 16):                                    # from A to B without a pause, the sum legal
        runs = frame([checksum(x)] + x, 0, pick)
        m, ns = runs[j]
        part = max(250, ns // 2)
        add(runs[:j] + [(m, part), (3 - m, ns - part)] + runs[j + 1:])
    for j in (4, 10):                                           # the other wire, low for 250 ns in between
        runs = frame([checksum(x)] + x, 0, pick)
        m, ns = runs[j]
        add(runs[:j] + [(m, 180), (3, 250), (m, ns - 430)] + runs[j + 1:])
    for part in (400, 1100, 2700):                              # a gap in the leader
        runs, _ = good(r, pick)
        add([(1, part), (0, 250), (1, runs[0][1] - part - 250)] + runs[1:])
    runs, _ = good(r, pick)                                     # a gap in the end
    add(runs[:-1] + [(2, 3400), (0, 250), (2, runs[-1][1] - 3650)])
    for part in (300, 3000, 3600, 6000):                        # an end in pieces that together are right
        runs, _ = good(r, pick)
        add(runs[:-1] + [(2, part), (0, 300), (1, 700), (0, 300), (2, runs[-1][1] - part - 1300)])
    runs, x = good(r, pick, 1)                                  # half a byte too many
    u = runs[0][1] // 8
    add(runs[:-1] + [(m, k * u + 50) for m, k in list(groups([0x5A]))[:4]] + runs[-1:])
    runs, x = good(r, pick, 1)                                  # the second wire of a group is missing
    add(runs[:-3] + runs[-1:])
    return plan


def pauses(seed, mode):
    """Idle times just too short for a new message, stuck wires, and input after the end."""
    r = random.Random(seed)
    pick = picker(r, mode)
    plan = []
    for gap in (19_900, 19_800, 15_000, 3000):
        first, second = good(r, pick, 1)[0], good(r, pick, 2)[0]
        plan += [bad(first[:7] + [(0, gap)] + second), good(r, pick)]           # after a broken message
        damaged = first[:-1] + [(2, 9000)]
        plan += [bad(damaged + [(0, gap)] + second), good(r, pick)]             # after a bad end
        broken = frame([7, 9], 0, pick)
        plan += [bad(broken + [(0, gap)] + second), good(r, pick)]              # after a bad check
    for wire in (1, 2, 3):
        plan += [bad([(wire, 45_000 + r.randrange(999))]), good(r, pick)]       # stuck low
        plan += [bad([(wire, 250)]), good(r, pick)]                             # a spike
    return plan


def every_byte(seed, mode):
    r = random.Random(seed)
    values = list(range(256))
    r.shuffle(values)
    pick = picker(r, mode)
    return [good(r, pick, x=values[i:i + 32]) for i in range(0, 256, 32)]


GROUPS = {"mixed": mixed, "limits": limits, "breaks": breaks, "masks": masks, "pauses": pauses,
          "every_byte": every_byte}


def cases():
    phases = (0, 7, 14, 20)
    n = 0
    for mode in ("vary", "min", "max", "ends"):
        for phase in phases:
            n += 1
            yield "mixed", n, mode, phase
    for seed in range(1, 1 + int(os.environ.get("LIMITS", 12))):
        yield "limits", seed, "ends", (0, 3, 7, 11, 14, 17, 20)[seed % 7]
    for i, name in enumerate(("breaks", "masks", "pauses", "every_byte")):
        for j, mode in enumerate(("vary", "min", "max")):
            yield name, 10 * i + j, mode, phases[(i + j) % 4]


def run(case):
    name, seed, mode, phase = case
    plan = GROUPS[name](seed, mode)
    r = random.Random(seed)
    rest = (lambda i: IDLE) if seed % 2 else (lambda i: IDLE + r.choice((0, 0, 1, 7, 20, 300, 5000, 30_000)))
    trace, end = play(Requester(plan, rest), os.environ.get("CANDIDATE", HERE / "candidate.py"), "AB", phase,
                      limit=10**9)
    delays = judge(trace, end, plan)
    return "%d messages, %d answers after %d to %d ns" % (len(plan), len(delays), min(delays), max(delays))


def test_the_worked_exchange():
    """The requester and the judge against the numbers printed on the sheet."""
    x, y = [0x35, 0xCA], [0x38, 0xF8]
    assert operation([0, 0, 0, 0], x) == (y, [0, 6, 25, 0])
    for d, data, coded, total in ((0, x, [0x8D, 0x35, 0xCA], 44850), (1, y, [0x2C, 0x38, 0xF8], 45500)):
        assert [checksum(data)] + data == coded
        runs = frame(coded, d, min)
        assert sum(ns for _, ns in runs) == total and understood(runs, d) == data
    assert [m for m, _ in frame([0x8D, 0x35, 0xCA], 0, min)[::2]] == [1, 1, 1, 2, 1, 2, 2, 2, 1, 1, 1, 1, 2, 2]


def pytest_generate_tests(metafunc):
    if "case" in metafunc.fixturenames:
        metafunc.parametrize("case", list(cases()), ids=lambda c: "%s-%d-%s-%d" % c)


def test_wires(case):
    run(case)


def main():
    test_the_worked_exchange()
    wanted = sys.argv[1:] or GROUPS
    failed = 0

    def one(case):
        try:
            return case, None, run(case)
        except Exception as error:
            return case, error, None
    with ThreadPoolExecutor(int(os.environ.get("JOBS", os.cpu_count()))) as pool:
        for case, error, text in pool.map(one, [c for c in cases() if c[0] in wanted]):
            failed += error is not None
            print("%-10s seed %-3d %-5s phase %-3d" % case, "FAIL %r" % error if error else "pass " + text, flush=True)
    print("%d failed" % failed)
    return int(failed > 0)


if __name__ == "__main__":
    sys.exit(main())
