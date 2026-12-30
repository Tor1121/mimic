"""Copperleaf: a requester and a judge written from the sheet, and the tests that use them.

    python3 test_candidate.py --repo PATH/mimic [--seeds 0 1 2] [--modes vary min max] [--phases 0 7 14 20]
    python3 -m pytest -q test_candidate.py          (MIMIC=PATH/mimic, a short selection)

PATH/mimic is the repository of the chip (or set MIMIC, or start inside it).
INVENTED_VERILOG=1 runs the chip's Verilog as well, after `make -C verif/replay`.

The requester sends 40 requests in one run and starts each one exactly 50000 ns after the last
edge on the wire, which is the earliest time the sheet allows. It never looks into the chip.
The judge sees only the recorded wire. It finds the frames in it again by itself.
"""
import argparse
import os
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
QUIET = 50_000
TURN = (12_000, 30_000)
LEADER = ((8_800, 9_100), (9_900, 10_200))      # request, answer
SEAL = (13_200, 13_500)
RUN1 = (1_100, 1_400)
RUN3 = (3_300, 3_600)

# The only complete exchange on the sheet: request and answer as (ns, low)
SHEET = """50000/A 58800/- 59900/A 63200/- 64300/A 65400/- 66500/A 69800/- 70900/A 72000/-
73100/A 76400/- 77500/A 80800/- 81900/A 83000/- 84100/A 85200/- 86300/A 87400/-
88500/A 91800/- 92900/A 94000/- 95100/A 98400/- 99500/A 100600/- 101700/A 102800/-
103900/A 107200/- 108300/A 111600/- 112700/A 116000/- 117100/A 118200/- 119300/A
120400/- 121500/A 122600/- 123700/A 124800/- 125900/A 127000/- 128100/A 129200/-
130300/A 131400/- 132500/A 145700/-"""
SHEET_ANSWER = """157700/A 167600/- 168700/A 172000/- 173100/A 176400/- 177500/A 180800/- 181900/A
183000/- 184100/A 187400/- 188500/A 191800/- 192900/A 194000/- 195100/A 196200/-
197300/A 198400/- 199500/A 200600/- 201700/A 205000/- 206100/A 209400/- 210500/A
211600/- 212700/A 213800/- 214900/A 218200/- 219300/A 222600/- 223700/A 227000/-
228100/A 229200/- 230300/A 233600/- 234700/A 235800/- 236900/A 238000/- 239100/A
240200/- 241300/A 242400/- 243500/A 244600/- 245700/A 258900/-"""


# ---- the sheet ---------------------------------------------------------------------------
def pack(x):
    return [*x, (sum(x) + len(x)) % 256]


def operation(x):
    return [(a + len(x)) % 256 for a in x]


def frame(coded, pick, direction=0):
    """Runs [low, ns] from the first fall to the last rise."""
    runs = [[1, pick(*LEADER[direction])], [0, pick(*RUN1)]]
    for byte in coded:
        for i in range(8):
            runs += [[1, pick(*(RUN3 if byte >> i & 1 else RUN1))], [0, pick(*RUN1)]]
    return runs + [[1, pick(*SEAL)]]


def within(ns, limits):
    return limits[0] <= ns <= limits[1]


def decode(runs, direction):
    """The payload, or None if anything at all is wrong. Limits are exact."""
    if len(runs) < 3 or len(runs) % 2 == 0 or [low for low, _ in runs] != [1 - i % 2 for i in range(len(runs))]:
        return None
    if not within(runs[0][1], LEADER[direction]) or not within(runs[-1][1], SEAL):
        return None
    if not all(within(ns, RUN1) for low, ns in runs if not low):
        return None
    bits = []
    for _, ns in runs[2:-1:2]:
        if not within(ns, RUN1) and not within(ns, RUN3):
            return None
        bits.append(int(within(ns, RUN3)))
    if len(bits) % 8 or not 2 <= len(bits) // 8 <= 33:
        return None
    coded = [sum(bit << i for i, bit in enumerate(bits[k:k + 8])) for k in range(0, len(bits), 8)]
    return coded[:-1] if pack(coded[:-1]) == coded else None


# ---- what is sent ------------------------------------------------------------------------
DAMAGE = ("check", "leader", "short", "data", "partial byte", "seal", "check", "leader", "short", "data",
          "no payload", "too long", "early seal", "split")


def damage(kind, x, r, pick):
    """A frame with one fault. Every wrong duration is at least 100 ns outside every range that counts there."""
    runs = frame(pack(x), pick)
    if kind == "check":
        return frame([*x, pack(x)[-1] ^ 1 << r.randrange(8)], pick)
    if kind == "leader":                        # also the answer's leader, a bit and a seal
        runs[0][1] = r.choice((1_250, 3_450, 6_600, 8_700, 9_200, 9_900, 10_200, 11_000, 13_350, 20_000))
    elif kind == "short":                       # stops after a low
        return runs[:r.randrange(1, len(runs) - 1) | 1]
    elif kind == "data":
        i = r.randrange(1, len(runs) - 1)
        runs[i][1] = r.choice((1_000, 1_500, 3_200, 3_700, 2_350, 4_500, 5_600, 8_950, 20_000) if runs[i][0]
                              else (1_000, 1_500, 700, 2_350, 3_450, 20_000, 49_900))
    elif kind == "partial byte":
        del runs[-1 - 2 * r.randrange(1, 8):-1]
    elif kind == "seal":
        runs[-1][1] = r.choice((9_000, 12_000, 13_100, 13_600, 14_600, 40_000))
    elif kind == "no payload":
        return frame([0] if r.random() < .7 else [], pick)
    elif kind == "too long":
        return frame(pack([r.randrange(256) for _ in range(r.choice((33, 34, 40, 65)))]), pick)
    elif kind == "early seal":                  # it closes reception: the good frame behind it does not count
        return [[1, pick(*SEAL)], [0, pick(*RUN1)]] + runs
    elif kind == "split":                       # a short high in the middle of a low
        i = r.randrange(0, len(runs), 2)
        runs[i:i + 1] = [[1, 500], [0, r.choice((250, 500))], [1, max(250, runs[i][1] - 750)]]
    return runs


def picker(mode, seed):
    r = random.Random(seed)
    return {"min": lambda a, b: a, "max": lambda a, b: b, "vary": r.randint, "ends": lambda a, b: r.choice((a, b))}[mode]


def requests(seed, mode, count=40):
    """[(kind, runs, expected answer or None)]. After every damaged request comes a good one."""
    r, pick, out = random.Random(seed), picker(mode, seed ^ 0x5EED), []
    lengths = [1, 2, 32, 3, 32, 4, 31, 8, 16] + [r.randint(1, 7) for _ in range(count)]
    contents = [lambda: r.randrange(256)] * 5 + [lambda: 0, lambda: 255, lambda: r.choice((0, 127, 128, 255))]
    kinds = list(DAMAGE)
    r.shuffle(kinds)
    for i in range(count):
        kind = kinds.pop() if i % 3 == 1 and kinds else "ok"
        n = r.randint(1, 7) if kind != "ok" else lengths.pop(0)
        value = r.choice(contents)
        x = [0x35, 0xCA] if i == 0 else [value() for _ in range(n)]
        runs = frame(pack(x), pick) if kind == "ok" else damage(kind, x, r, pick)
        out.append((kind, runs, operation(x) if kind == "ok" else None))
    return out


class Requester:
    """Sends each request as soon as the wire was high for 50000 ns, whoever made the last edge."""

    def __init__(self, frames, quiet=QUIET):
        self.frames, self.quiet = list(frames), quiet
        self.edges, self.starts = [], []
        self.level, self.due, self.sending = 1, quiet, False

    def step(self, now, changes, wake):
        drive = {}
        if wake and self.due == now:
            if not self.edges:                  # the next request starts here
                self.starts.append(now)
                at = now
                for low, ns in self.frames.pop(0):
                    self.edges.append((at, low))
                    at += ns
                self.edges.append((at, 0))
                self.sending = True
            _, low = self.edges.pop(0)
            drive = {"A": 0 if low else None}
            self.due = self.edges[0][0] if self.edges else None
            self.sending = bool(self.edges)
        if "A" in changes:
            self.level = changes["A"]
            if not self.sending:
                self.due = now + self.quiet if self.level and self.frames else None
        return drive, self.due


# ---- the judge ---------------------------------------------------------------------------
def judge(trace, starts, sent):
    """A list of faults, and a list of (delay, answer runs). It uses the wire and the times the requests began."""
    faults, answers, at = [], [], [t for t, _ in trace]
    for a, b in zip(at, at[1:]):
        if b - a < 250:
            faults.append("two edges %d ns apart at %d" % (b - a, b))
    if len(starts) != len(sent):
        faults.append("%d of %d requests were sent" % (len(starts), len(sent)))
    for i, (kind, runs, expected) in enumerate(sent[:len(starts)]):
        start, stop = starts[i], starts[i + 1] if i + 1 < len(starts) else at[-1] + QUIET
        end = start + sum(ns for _, ns in runs)
        name = "request %d, %s, " % (i + 1, kind)
        mine = [(t, 1 - c["A"]) for t, c in trace if start <= t < stop]
        seen = [[low, b - a] for (a, low), (b, _) in zip(mine, mine[1:])]
        if seen[:len(runs)] != [list(run) for run in runs]:
            faults.append(name + "the wire was disturbed while the request came")
        if (decode(runs, 0) is None) != (expected is None):
            faults.append(name + "the test itself is wrong")
        tail = [m for m in mine if m[0] > end]
        if expected is None:
            if tail:
                faults.append(name + "an answer to a damaged request at %d" % tail[0][0])
            continue
        if not tail:
            faults.append(name + "no answer")
            continue
        delay = tail[0][0] - end
        answer = [[low, b - a] for (a, low), (b, _) in zip(tail, tail[1:])]
        answers.append((delay, answer))
        if not within(delay, TURN):
            faults.append(name + "the answer starts after %d ns" % delay)
        if tail[-1][1]:
            faults.append(name + "the wire stays low")
        if decode(answer, 1) != expected:
            faults.append(name + "wrong answer %s, expected %s, runs %s" % (decode(answer, 1), expected, answer))
    return faults, answers


# ---- running it --------------------------------------------------------------------------
def tool(repo=None):
    for root in [repo, os.environ.get("MIMIC"), Path.cwd(), *Path.cwd().parents, HERE, *HERE.parents,
                 *(p / "mimic" for p in (Path.cwd(), HERE, HERE.parent))]:
        if root and (Path(root) / "verif/invented/play.py").exists():
            sys.path.insert(0, str(Path(root).resolve() / "verif/invented"))
            from play import play
            return play
    raise SystemExit("where is the repository? Use --repo or MIMIC")


def trial(sent, phase=0, quiet=QUIET, repo=None):
    requester = Requester([runs for _, runs, _ in sent], quiet)
    trace, _ = tool(repo)(requester, HERE / "candidate.py", "A", phase)
    return judge(trace, requester.starts, sent)


def entries(text):
    return [(int(ns), int(pins == "A")) for ns, pins in (entry.split("/") for entry in text.split())]


def runs_of(edges):
    return [[low, b - a] for (a, low), (b, _) in zip(edges, edges[1:])]


def test_the_sheet_and_this_file_agree():
    request, answer = runs_of(entries(SHEET)), runs_of(entries(SHEET_ANSWER))
    assert request == frame([0x35, 0xCA, 0x01], min) and answer == frame([0x37, 0xCC, 0x05], min, 1)
    assert decode(request, 0) == [0x35, 0xCA] and decode(answer, 1) == operation([0x35, 0xCA]) == [0x37, 0xCC]


def test_the_exchange_on_the_sheet():
    faults, answers = trial([("ok", runs_of(entries(SHEET)), [0x37, 0xCC])])
    assert not faults and len(answers) == 1


def test_a_mixed_run():
    sent = requests(1, "vary", 12)
    faults, answers = trial(sent, 7)
    assert not faults and len(answers) == sum(y is not None for _, _, y in sent)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo")
    parser.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2])
    parser.add_argument("--modes", nargs="+", default=["vary", "min", "max"], choices=("vary", "min", "max", "ends"))
    parser.add_argument("--phases", type=int, nargs="+", default=[0])
    parser.add_argument("--count", type=int, default=40)
    a = parser.parse_args()
    test_the_sheet_and_this_file_agree()
    failed = 0
    for mode in a.modes:
        for seed in a.seeds:
            for phase in a.phases:
                sent = requests(seed, mode, a.count)
                faults, answers = trial(sent, phase, repo=a.repo)
                delays = [d for d, _ in answers]
                lows = sorted({ns for _, runs in answers for low, ns in runs[2:-1] if low})
                highs = sorted({ns for _, runs in answers for low, ns in runs if not low})
                print("%s %s seed %d phase %d: %d requests, %d answers, delay %d to %d, low %s, high %s, leader %s, seal %s"
                      % ("FAIL" if faults else "PASS", mode, seed, phase, len(sent), len(answers), min(delays, default=0), max(delays, default=0),
                         lows, highs, sorted({r[0][1] for _, r in answers}), sorted({r[-1][1] for _, r in answers})), flush=True)
                for fault in faults:
                    print("    " + fault)
                failed += bool(faults)
    print("%d runs failed" % failed if failed else "all runs passed")
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())
