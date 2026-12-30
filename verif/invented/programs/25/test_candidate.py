"""Porcelain: a requester and a judge written from the sheet, for candidate.py.

    python3 test_candidate.py [--repo PATH/TO/mimic]                 the whole set, about 20 minutes
    python3 test_candidate.py [--repo ...] NAME MODE SEED PHASE      one run
    MIMIC=PATH/TO/mimic python3 -m pytest test_candidate.py

NAME is sheet, plan, body, frame, pauses, long or limits (see SETS), MODE is vary, min or max.
With INVENTED_VERILOG=1 the chip's Verilog runs along. The judge sees nothing but the wires.
Neither side shares code with the candidate.
"""
import os
from pathlib import Path
import random
import sys

WIRES = "ABC"
QUIET = 20_000
HERE = Path(__file__).resolve().parent


def find_play(repo=None):
    tried = [repo or os.environ.get("MIMIC")] + [d / n for d in (HERE, *HERE.parents) for n in (".", "mimic")]
    for root in tried:
        if root and (Path(root) / "verif/invented/play.py").is_file():
            sys.path.insert(0, str(Path(root) / "verif/invented"))
            from play import play
            return play
    raise SystemExit("where is the repository? --repo PATH or MIMIC=PATH")


# ---- the sheet: bytes ---------------------------------------------------------------------------
def check_byte(x):
    c = 0
    for j, a in enumerate(x):
        c += a ^ 85 if j % 2 else a ^ 170
    return c % 256


def packed(x, wrong=0):
    r = (len(x) + 1) // 2
    return [*x[:r], check_byte(x) ^ wrong, *x[r:]]


def operation(s, x):
    y = []
    for a in x:
        if a < 128 and len(s) < 8:
            s.append(a)
            y.append(len(s) + a)
        elif s:
            y.append(a ^ s.pop())
        else:
            y.append(a ^ 255)
    return y


# ---- the sheet: wires. A frame is a list of [mask on the sheet, k] -------------------------------
def body(coded):
    runs, p = [], 0
    for b in coded:
        for i in range(4):
            v = b >> 2 * i & 3
            runs += [[3, 1], [1 + p % 2, 1 + v], [3, 1], [0, 1 + v % 2]]
            p = v
    return runs


def frame(coded, d=0):
    return [[1, 8 + d], [0, 1], *body(coded), [2, 12]]


def timed(runs, pick):
    """[mask, k] becomes [mask, ns]. A run that has a third number has that duration."""
    return [[r[0], r[2] if len(r) == 3 else pick(r[1] * 650, r[1] * 650 + 150)] for r in runs]


def physical(mask, d):      # bit 0 is A in a request and C in an answer. A mask with "C" sinks C as well
    return {w for i, w in enumerate("CB" if d else "AB") if mask >> i & 1} | ({"C"} if mask & 4 else set())


def read_answer(runs):
    """The payload of an answer given as [(wires low, ns)], or the reason why it is none."""
    kinds = []
    for low, ns in runs:
        k = ns // 650
        if not k * 650 <= ns <= k * 650 + 150:
            return "a run of %d ns" % ns
        if low - {"B", "C"}:
            return "A is low"
        kinds.append((("C" in low) + 2 * ("B" in low), k))
    if kinds[:2] != [(1, 9), (0, 1)] or kinds[-1] != (2, 12):
        return "leader or seal"
    inside, groups, p = kinds[2:-1], [], 0
    if len(inside) % 16:
        return "no whole bytes"
    for i in range(0, len(inside), 4):
        v = inside[i + 1][1] - 1
        if not 0 <= v <= 3 or inside[i:i + 4] != [(3, 1), (1 + p % 2, 1 + v), (3, 1), (0, 1 + v % 2)]:
            return "group %d" % (i // 4)
        groups.append(v)
        p = v
    coded = [sum(g << 2 * j for j, g in enumerate(groups[i:i + 4])) for i in range(0, len(groups), 4)]
    n = len(coded) - 1
    if not 1 <= n <= 32:
        return "%d bytes" % len(coded)
    r = (n + 1) // 2
    x = coded[:r] + coded[r + 1:]
    return x if packed(x) == coded else "check"


# ---- the requests ------------------------------------------------------------------------------
class Case:
    """What goes over the wires, and the payload if it is a valid request."""

    def __init__(self, runs, x=None, why="ok", pause=QUIET):
        self.runs, self.x, self.why, self.pause = runs, x, why, pause


def good(x, **more):
    return Case(frame(packed(x)), x, **more)


def payload(r, n=None):
    n = n or r.randint(1, 7)
    kind = r.randrange(4)
    if kind == 0:
        return [r.randrange(128) for _ in range(n)]     # fills the stack
    if kind == 1:
        return [r.randrange(128, 256) for _ in range(n)]
    return [r.randrange(256) for _ in range(n)]


def wrong_time(r, k):
    """At least 100 ns away from every legal length."""
    return r.choice([k * 650 - 100, k * 650 + 250, k * 650 + 150 + r.randint(100, 400), k * 650 - r.randint(100, 390)])


def sheet_cases(r):
    return [good([0x35, 0xCA])]


def plan_cases(r):
    """40 requests, 12 of them damaged, in the manner of the practice tests."""
    lengths = {0: 1, 1: 2, 2: 32, 3: 3, 5: 3, 6: 4, 9: 8, 12: 16, 28: 1, 35: 1, 39: 5}
    fixed = {0, 1, 3, 5, 6, 8, 9, 12, 16, 24, 28, 32, 35, 39}
    bad = dict(zip(r.sample([i for i in range(40) if i not in fixed], 12), ["check", "leader", "short", "time"] * 3))
    cases = []
    for i in range(40):
        x = payload(r, lengths.get(i))
        runs = frame(packed(x))
        if i not in bad:
            cases.append(good(x))
        elif bad[i] == "check":
            cases.append(Case(frame(packed(x, 1)), why="check"))
        elif bad[i] == "leader":
            cases.append(Case([[1, r.choice([7, 9, 10, 5])]] + runs[1:], why="leader"))
        elif bad[i] == "short":
            j = r.randrange(2, len(runs) - 1)
            cases.append(Case(cut(runs, j), why="short"))
        else:
            j = r.randrange(1, len(runs) - 1)
            m, k = runs[j]
            cases.append(Case(runs[:j] + [[m, k, wrong_time(r, k)]] + runs[j + 1:], why="time of run %d" % j))
    return cases


def cut(runs, j):
    """The first j runs, or a few less, so that the last one is not idle."""
    while not runs[j - 1][0]:
        j -= 1
    return runs[:j]


def followed(r, damaged):
    """Every damaged message is followed by a good one, which shows the state as well."""
    cases = [good(payload(r))]
    for case in damaged:
        cases += [case, good(payload(r))]
    return cases


def body_cases(r):
    """Every place of a group, every kind of wrong run."""
    damaged = []
    for place in range(4):
        for sign in range(4):
            x = payload(r, r.randint(1, 3))
            runs = frame(packed(x))
            j = 2 + place + 4 * r.randrange((len(runs) - 3) // 4)
            m, k = runs[j]
            ns = [k * 650 - 100, k * 650 + 250, k * 650 + 325, k * 650 + 650 + r.randint(0, 150)][sign]
            damaged.append(Case(runs[:j] + [[m, k, ns]] + runs[j + 1:], why="run %d of %d ns" % (j, ns)))
    for name in ("other wire", "idle for the gap", "gap for idle", "both released late", "blink", "no gap", "five"):
        x = payload(r, 2)
        runs = frame(packed(x))
        g = 2 + 4 * r.randrange((len(runs) - 3) // 4)
        a, one, b, rest = runs[g:g + 4]
        new = {"other wire": [a, [3 - one[0], one[1]], b, rest],
               "idle for the gap": [a, [0, one[1]], b, rest],
               "gap for idle": [a, one, b, [1, rest[1]]],
               "both released late": [a, one, b, [1, 1, 300], [0, 1, 400]] + ([[0, 1]] if rest[1] == 2 else []),
               "blink": [a, one, [3, 1, 300], [0, 1, 300], b, rest],
               "no gap": [a, rest],
               "five": [a, [one[0], 5], b, rest]}[name]
        damaged.append(Case(joined(runs[:g] + new + runs[g + 4:]), why=name))
    return followed(r, damaged)


def joined(runs):
    """Two runs of the same mask are one."""
    out = []
    for m, *more in runs:
        if out and out[-1][0] == m:
            before = out.pop()
            total = sum(b[1] if len(b) > 1 else b[0] * 650 for b in (before[1:], more))
            more = [1, total]
        out.append([m, *more])
    return out


def frame_cases(r):
    damaged = []
    x = payload(r, 3)
    runs = frame(packed(x))
    for ns in (5100, 5450, 4600, 5900, 5925, 2000, 300, 7800, 12000):
        damaged.append(Case([[1, 8, ns]] + runs[1:], why="leader %d" % ns))
    damaged.append(Case([[2, 8]] + runs[1:], why="leader on B"))
    damaged.append(Case([[3, 8]] + [[0, 1]] + runs[2:], why="leader on both"))
    damaged.append(Case([[5, 8]] + runs[1:], why="C is low in the leader"))
    for ns in (550, 900, 1300, 300):
        damaged.append(Case([runs[0], [0, 1, ns]] + runs[2:], why="first idle %d" % ns))
    for ns in (7700, 8050, 7150, 8450, 650, 15000):
        damaged.append(Case(runs[:-1] + [[2, 12, ns]], why="seal %d" % ns))
    damaged.append(Case(runs[:-1] + [[1, 12]], why="seal on A"))
    damaged.append(Case(runs[:-1] + [[3, 12]], why="seal on both"))
    damaged.append(Case(runs[:-1] + [[2, 12], [3, 1]], why="more after the seal"))
    damaged.append(Case(runs[:-1] + [[6, 12]], why="C is low in the seal"))
    for groups in (1, 2, 3):
        damaged.append(Case(runs[:-1] + runs[2:2 + 4 * groups] + [[2, 12]], why="%d groups too many" % groups))
    damaged.append(Case(runs[:2] + [[2, 12]], why="no byte"))
    damaged.append(Case(frame([170]), why="one coded byte"))
    damaged.append(Case(frame([]) , why="no byte"))
    damaged.append(Case(frame(packed(x), 1), why="leader of an answer"))
    c = packed(x)
    damaged.append(Case(frame([*x, c[2]]), why="check at the end"))
    for j in (1, 2, 3, 4, 5, 6, 9, 13, 16, 18, 20, len(runs) - 1):
        damaged.append(Case(cut(runs, j), why="ends after %d runs" % j))
    return followed(r, damaged)


def pause_cases(r):
    """What comes too early belongs to the turn before, also after power-up and after an answer."""
    early = [Case(frame(packed([1, 2])), why="too early", pause=p) for p in (19_900, 19_900, 9_000)]
    cases = [early[0], good(payload(r)), early[1], good(payload(r)), early[2]]
    for wait in (19_900, 19_900, 19_000, 12_000, 8_100, 2_000):
        x = payload(r, 2)
        broken = frame(packed(x, 4))
        cases += [good(payload(r)),
                  Case(broken + [[0, 0, wait]] + frame(packed(x)), why="%d ns after a closed message" % wait),
                  good(payload(r)),
                  Case(broken[:11] + [[0, 0, wait]] + frame(packed(x)), why="%d ns after a broken message" % wait),
                  good(payload(r)),
                  Case([[1, 1, 300], [0, 0, wait]] + frame(packed(x)), why="%d ns after a spike" % wait)]
    for pause in (20_000, 20_001, 20_013, 20_020, 20_600, 27_777, 100_000, 1_900_000, 2_500_000):
        cases.append(good(payload(r, 2), pause=pause))
    cases.append(Case([[3, 1, 400_000]], why="stuck low"))
    cases.append(good(payload(r)))
    return cases


def long_cases(r):
    cases = [good([0] * 32), good([255] * 32), good([170] * 32), good([0, 255] * 16), good([127] * 32),
             good([1, 2, 3, 4, 5, 6, 7, 8, 9]), good([200] * 9), Case(frame([170] * 34), why="34 coded bytes"),
             Case(frame(packed([0] * 33)), why="33 bytes"), Case(frame(packed([0] * 40)), why="40 bytes")]
    for n in range(1, 33):
        cases.append(good(payload(r, n)))
    return cases


def limit_cases(r):
    """Every run of a frame exactly at both limits and 100 ns outside, at any moment of the chip's clock."""
    cases, runs = [], frame(packed([0xE4]))
    for j, (m, k) in enumerate(runs):
        for ns, x in ((k * 650, [0xE4]), (k * 650 + 150, [0xE4]), (k * 650 - 100, None), (k * 650 + 250, None)):
            others = [[a, b, b * 650 + r.choice((0, 150))] for a, b in runs]
            cases.append(Case(others[:j] + [[m, k, ns]] + others[j + 1:], x, "run %d of %d ns" % (j, ns),
                              QUIET + r.randint(0, 20)))
    r.shuffle(cases)
    return cases


SETS = {"sheet": sheet_cases, "plan": plan_cases, "body": body_cases, "frame": frame_cases, "pauses": pause_cases,
        "long": long_cases, "limits": limit_cases}


# ---- the requester ------------------------------------------------------------------------------
class Requester:
    """Sends the cases. Each starts `pause` after the last edge of anyone, the first after power-up."""

    def __init__(self, cases, pick):
        self.cases, self.pick = cases, pick
        self.sent = []                      # for each case: the edges [(ns, wires low)]
        self.queue, self.low, self.levels = [], set(), dict.fromkeys(WIRES, 1)
        self.due = cases[0].pause

    def step(self, now, changes, wake):
        self.levels.update(changes)
        if wake and self.due == now and not self.queue:
            t = now
            for mask, ns in timed(self.cases[len(self.sent)].runs, self.pick):
                self.queue.append((t, physical(mask, 0)))
                t += ns
            self.queue.append((t, set()))
            self.sent.append(list(self.queue))
        drive = {}
        if wake and self.queue and self.queue[0][0] == now:
            _, low = self.queue.pop(0)
            drive = {w: 0 if w in low else None for w in sorted(low ^ self.low)}
            self.low = low
            self.due = self.queue[0][0] if self.queue else None
        if changes and not self.queue:
            self.due = None
            if all(self.levels.values()) and len(self.sent) < len(self.cases):
                self.due = now + self.cases[len(self.sent)].pause
        return drive, self.due


def judge(trace, cases, sent):
    """Nothing but the wires: every request untouched, every answer right, silence where it belongs."""
    masks, low, last = [], set(), {}
    for now, changes in trace:
        for w, level in changes.items():
            assert now - last.get(w, -250) >= 250, "edges too close at %d" % now
            last[w] = now
            low = low - {w} if level else low | {w}
        masks.append((now, set(low)))
    assert not low, "a wire stays low"
    assert len(sent) == len(cases)
    s, delays = [], []
    for i, case in enumerate(cases):
        name = "request %d (%s)" % (i + 1, case.why)
        begin, end = sent[i][0][0], sent[i][-1][0]
        until = sent[i + 1][0][0] if i + 1 < len(sent) else 1 << 62
        assert [m for m in masks if begin <= m[0] <= end] == sent[i], name + ": the device disturbed it"
        reply = [m for m in masks if end < m[0] < until]
        if case.x is None:
            assert not reply, name + ": must be silent"
            continue
        assert reply, name + ": no answer"
        late = 2000 * (case.x[-1] // 128)
        delay = reply[0][0] - end
        assert 3300 + late <= delay <= 6000 + late, name + ": starts after %d" % delay
        delays.append(delay - late)
        runs = [(a[1], b[0] - a[0]) for a, b in zip(reply, reply[1:])]
        got = read_answer(runs)
        y = operation(s, case.x)
        assert got == y, "%s: %s instead of %s" % (name, got, y)
    return "%d requests, %d answered, start %d to %d ns" % (len(cases), len(delays), min(delays), max(delays))


def run(name, mode="vary", seed=1, phase=0, repo=None, candidate=HERE / "candidate.py"):
    play = find_play(repo)
    cases = SETS[name](random.Random("%s %s" % (name, seed)))
    pick = {"vary": random.Random("time %s" % seed).randint, "min": min, "max": max}[mode]
    requester = Requester(cases, pick)
    trace, _ = play(requester, candidate, WIRES, phase, 200_000_000)
    return judge(trace, cases, requester.sent)


def test_the_requester_draws_the_sheet():
    """The worked exchange: first and last entries of both frames, and the coded bytes."""
    assert packed([0x35, 0xCA]) == [0x35, 0x3E, 0xCA]
    assert operation([], [0x35, 0xCA]) == [0x36, 0xFF] and packed([0x36, 0xFF]) == [0x36, 0x46, 0xFF]
    ends = []
    for x, d, t in (([0x35, 0xCA], 0, 20_000), ([0x36, 0xFF], 1, 87_050)):
        at, edges = t, []
        for mask, ns in timed(frame(packed(x), d), min):
            edges.append((at, "".join(sorted(physical(mask, d)))))
            at += ns
        ends.append((edges, at))
    assert ends[0][1] == 81_750 and ends[1][1] == 152_050
    assert ends[0][0][:9] == [(20000, "A"), (25200, ""), (25850, "AB"), (26500, "A"), (27800, "AB"), (28450, ""),
                              (29750, "AB"), (30400, "B"), (31700, "AB")]
    assert ends[0][0][-3:] == [(72000, "AB"), (72650, ""), (73950, "B")]
    assert ends[1][0][:5] == [(87050, "C"), (92900, ""), (93550, "BC"), (94200, "C"), (96150, "BC")]
    assert ends[1][0][-3:] == [(142300, "BC"), (142950, ""), (144250, "B")]


PLAN = [("sheet", "min", 1, 0)]
PLAN += [("plan", "vary", s, p) for s, p in ((1, 0), (2, 7), (3, 14), (4, 20), (5, 3))]
PLAN += [("plan", "min", 6, 7), ("plan", "max", 7, 14)]
PLAN += [(n, m, s, p) for n in ("body", "frame", "pauses", "long")
         for m, s, p in (("vary", 11, 0), ("min", 12, 7), ("max", 13, 14), ("vary", 14, 20))]

PLAN += [("limits", "vary", s, p) for s, p in ((21, 0), (22, 7), (23, 14), (24, 20))]


def pytest_generate_tests(metafunc):
    if "one" in metafunc.fixturenames:
        metafunc.parametrize("one", PLAN, ids=lambda o: "-".join(map(str, o)))


def test_on_the_chip(one):
    run(*one)


def main(arguments):
    repo = None
    if arguments[:1] == ["--repo"]:
        repo, arguments = arguments[1], arguments[2:]
    test_the_requester_draws_the_sheet()
    todo = [(arguments[0], arguments[1], int(arguments[2]), int(arguments[3]))] if arguments else PLAN
    failed = 0
    for one in todo:
        try:
            print("pass", *one, run(*one, repo=repo), flush=True)
        except (AssertionError, RuntimeError) as error:
            failed += 1
            print("FAIL", *one, type(error).__name__, error, flush=True)
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
