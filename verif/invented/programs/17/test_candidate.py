"""My test of candidate.py: a requester and a judge, both written from the sheet alone.

    python3 test_candidate.py                      the worked exchange of the sheet, then a short round
    python3 test_candidate.py forty  SEED MODE PHASE     40 requests, 12 of them damaged; MODE is vary, min or max
    python3 test_candidate.py harm   SEED MODE PHASE     every kind of damage, each followed by a good message
    python3 test_candidate.py limits SEED UNIT PHASE     every limit, exact and outside, for one unit 650..690
    python3 test_candidate.py long   SEED MODE PHASE     messages of 28 to 32 bytes, the fast ones among them
    python3 test_candidate.py pauses SEED MODE PHASE     pauses of up to 5 ms between messages
    python3 test_candidate.py idle   SEED MODE PHASE     a pause of 19.9 us and one of 20 us
    pytest test_candidate.py

MIMIC names the repository if this file is not in verif/invented or beside it. INVENTED_VERILOG=1 runs
the chip's Verilog as well.
"""
import os
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
for place in (os.environ.get("MIMIC", "."), HERE, HERE / "mimic", HERE.parent, *HERE.parents):
    for folder in (Path(place), Path(place) / "verif" / "invented"):
        if (folder / "play.py").is_file():
            sys.path.insert(0, str(folder.resolve()))
            break
from play import play  # noqa: E402

CANDIDATE = HERE / "candidate.py"
IDLE, TURN = 20_000, (4_000, 12_000)
SHEET = """
REQ
20000/A 25200/- 25850/A 26500/- 28450/B 29100/- 29750/A 30400/- 31050/B 32350/-
33000/A 33650/- 35600/B 36250/- 36900/A 37550/- 40150/B 41450/- 42100/A 42750/-
44700/B 45350/- 46000/A 46650/- 47300/B 48600/- 49250/A 49900/- 51850/B 52500/-
53150/A 53800/- 55100/B 56400/- 57050/A 57700/- 58350/B 59000/- 59650/A 60300/-
60950/B 62250/- 62900/A 63550/- 66150/B 66800/- 67450/A 68100/- 70050/B 71350/-
72000/B 79800/-
"""


# ---- the bytes ------------------------------------------------------------------------------------

def check_byte(x):
    c = 0
    for j, a in enumerate(x):
        c += a * x[j - 1]
    return (c + len(x) + x[-1]) % 256


def pack(x):
    return x[::-1] + [check_byte(x)]


def unpack(coded):
    if not 2 <= len(coded) <= 33:
        return None
    x = coded[:-1][::-1]
    return x if check_byte(x) == coded[-1] else None


class State:
    def __init__(self):
        self.s = [1, 2, 4, 8, 16, 32, 64, 128]

    def answer(self, x):
        y = []
        for j, a in enumerate(x):
            h = (x[0] + j) % 8
            self.s[h] ^= a
            y.append(self.s[h])
        return y


# ---- the wires: a frame is a list of [mask, k or None, ns] --------------------------------------------

def frame(coded, pick, d=0, unit=None):
    """pick(shortest, longest) chooses every time."""
    h = 9 if d else 8
    lead = pick(650 * h, 691 * h - 1) if unit is None else pick(unit * h, unit * h + h - 1)
    u = lead // h
    ks = [(0, 1)]
    p = 0
    for b in coded:
        for i in range(4):
            v = b >> 2 * i & 3
            ks += [(1, 1), (0, 1 + (v - p) % 4), (2, 1 + i % 2), (0, 1)]
            p = v
    ks.append((2, 12))
    return [[1, None, lead]] + [[m, k, pick(k * u, k * u + 150)] for m, k in ks]


def decode(spans, d):
    """The coded bytes of a complete frame, or None if one rule is broken. spans: (mask, ns)."""
    h, spans = (9 if d else 8), [tuple(s) for s in spans]
    if len(spans) < 3 or spans[0][0] != 1 or not 650 * h <= spans[0][1] < 691 * h:
        return None
    u = spans[0][1] // h

    def is_run(span, mask, k):
        return span[0] == mask and k * u <= span[1] <= k * u + 150
    body = spans[2:-1]
    if not is_run(spans[1], 0, 1) or not is_run(spans[-1], 2, 12) or len(body) % 16:
        return None
    coded, p = [], 0
    for at in range(0, len(body), 16):
        byte = 0
        for i in range(4):
            a, gap, echo, rest = body[at + 4 * i:at + 4 * i + 4]
            step = [k for k in range(1, 5) if is_run(gap, 0, k)]
            if not (is_run(a, 1, 1) and step and is_run(echo, 2, 1 + i % 2) and is_run(rest, 0, 1)):
                return None
            p = (p + step[0] - 1) % 4
            byte |= p << 2 * i
        coded.append(byte)
    return coded


# ---- damage --------------------------------------------------------------------------------------------

def tile(f, wanted, r):
    return r.choice([i for i, (m, k, _) in enumerate(f) if wanted(i, m, k)])


def damage(kind, f, coded, r, pick):
    """A copy of a good frame with one fault, as [mask, ns]."""
    f = [s[:] for s in f]
    u, n = f[0][2] // 8, len(f)
    body = range(2, n - 1)
    if kind == "unknown":                           # the leader
        f[0][2] = r.choice([1500, 3000, 4000, 4600, 5000, 5100, 5627, 5700, 5850, 6100, 6300, 6500, 6700, 6900,
                            7100, 7300, 7500, 8000, 10000, 12000, 17000])
    elif kind == "short":                           # it stops, with a pin low or after the pin was released
        j = r.randrange(1, n - 1)
        f = f[:j + 1] if f[j][0] else f[:j]
    elif kind == "timing":                          # between the legal times
        i = tile(f, lambda i, m, k: 0 < i < n - 1, r)
        f[i][2] = r.choice([u - 100, u + 250, 1000, 1070, 1150, 2 * u - 100, 2 * u + 250, 1750, 2350, 2400,
                            3000, 3300, 4500, 6000, 9000, 12000, 16000])
        if any(k * u - 100 < f[i][2] < k * u + 250 for k in (1, 2, 3, 4)):
            f[i][2] = 1070
    elif kind == "blip":                            # as short as a wire may be
        f[tile(f, lambda i, m, k: i in body, r)][2] = r.randint(250, 540)
    elif kind == "echo":                            # one echo has the length of the other kind
        i = tile(f, lambda i, m, k: m == 2 and i in body, r)
        k = 3 - f[i][1]
        f[i][2] = pick(k * u, k * u + 150)
    elif kind in ("long A", "long gap", "long echo"):   # a legal length in the wrong place
        want = {"long A": (1, 1), "long gap": (0, 1), "long echo": (2, 2)}[kind]
        i = tile(f, lambda i, m, k: i > 0 and (m, k) == want and i < n - 1 and
                 (kind != "long gap" or i % 4 == 1), r)
        k = r.choice([3, 4] if kind == "long echo" else [2, 3, 4])
        f[i][2] = pick(k * u, k * u + 150)
    elif kind == "step 5":
        i = tile(f, lambda i, m, k: m == 0 and i % 4 == 3 and i in body, r)
        f[i][2] = pick(5 * u, 5 * u + 150)
    elif kind == "seal":
        f[-1][2] = r.choice([650, 1300, 2600, 5000, 7000, 7600, 7699, 8531, 8700, 9000, 10800, 14000, 30000])
    elif kind == "seal A":                          # the last run on the wrong pin
        f[-1][0] = 1
    elif kind == "swap":                            # A and B exchanged in one place
        i = tile(f, lambda i, m, k: m and i in body, r)
        f[i][0] = 3 - f[i][0]
    elif kind == "lead B":
        f[0][0] = 2
    elif kind == "lead both":
        f[0][0] = 3
    elif kind == "both":                            # both pins low
        f[tile(f, lambda i, m, k: m and i, r)][0] = 3
    elif kind == "turned":                          # A lets go and B falls at once
        i = tile(f, lambda i, m, k: m and i in body, r)
        half = f[i][2] // 2
        f[i:i + 1] = [[f[i][0], None, half], [3 - f[i][0], None, f[i][2] - half]]
    elif kind == "joined":                          # B falls 100 ns before A lets go
        i = tile(f, lambda i, m, k: m == 1 and i in body, r)
        f[i:i + 2] = [[1, None, f[i][2] - 100], [3, None, 100]]
    elif kind == "no gap":                          # an echo and the next A without a pause
        i = tile(f, lambda i, m, k: m == 0 and i > 1 and i % 4 == 1 and i < n - 2, r)
        del f[i]
    elif kind == "group lost":
        i = 2 + 4 * r.randrange(len(body) // 4)
        del f[i:i + 4]
    elif kind == "groups lost":                     # two of a byte: the echoes still alternate
        i = 2 + 16 * r.randrange(len(coded)) + 4 * r.randrange(3)
        del f[i:i + 8]
    elif kind == "group more":
        i = 2 + 4 * r.randrange(len(body) // 4)
        f[i:i] = [s[:] for s in f[i:i + 4]]
    elif kind == "cut in two":                      # a pause that is just too short for a new message
        i = tile(f, lambda i, m, k: m == 0, r)
        f[i][2] = r.choice([12_000, 19_000, 19_900])
    elif kind == "stuck":                           # a wire hangs for longer than a pause between messages
        f[tile(f, lambda i, m, k: m, r)][2] = r.randint(20_500, 200_000)
    elif kind in ("too soon", "too soon after a seal"):     # a good message 19.9 us after a damaged one
        first = [s[:] for s in f]
        if kind == "too soon":
            first = first[:2 * r.randrange(1, n // 2) + 1]
        else:
            first[2][2] = 1070
        f = first + [[0, None, r.choice([1000, 5000, 19_000, 19_900])]] + f
    else:
        raise ValueError(kind)
    return [[m, ns] for m, _, ns in f]


COUNTS = {"one byte": 1, "34 bytes": 34, "no byte": 0}
KINDS = ("check unknown short timing blip echo seal swap both turned joined".split() +
         ["long A", "long gap", "long echo", "step 5", "seal A", "lead B", "lead both", "no gap", "group lost",
          "groups lost", "group more", "cut in two", "stuck", "too soon", "too soon after a seal", *COUNTS])


# ---- the requester ---------------------------------------------------------------------------------------

class Requester:
    """Sends its messages one after another, each after the wires were idle for a while."""

    def __init__(self, messages):
        self.messages = messages        # (what, spans, pause before it, the answer or None)
        self.sent = []                  # (start, end)
        self.low = {}
        self.queue = []
        self.next = messages[0][2]

    def step(self, now, changes, wake):
        drive = {}
        self.low.update(changes)
        if wake and now == self.next:
            if not self.queue:
                _, spans, _, _ = self.messages[len(self.sent)]
                t, self.queue = now, []
                for mask, ns in spans:
                    self.queue.append((t, mask))
                    t += ns
                self.queue.append((t, 0))
                self.sent.append((now, t))
                self.mask = 0
            _, mask = self.queue.pop(0)
            drive = {w: 0 if mask >> i & 1 else None for i, w in enumerate("AB") if (mask ^ self.mask) >> i & 1}
            self.mask = mask
            self.next = self.queue[0][0] if self.queue else None
        if changes and not self.queue:      # an edge of the last message or of an answer
            idle = all(self.low.values()) and len(self.sent) < len(self.messages)
            self.next = now + self.messages[len(self.sent)][2] if idle else None
        return drive, self.next


def judge(requester, trace):
    """Every edge and every time of every answer. Raises AssertionError."""
    assert len(requester.sent) == len(requester.messages), "not every message was sent"
    level, changed = dict.fromkeys("ABC", 1), {}
    masks = []
    for at, changes in trace:
        for wire, value in changes.items():
            assert at - changed.get(wire, -250) >= 250, "edges of %s too close at %d" % (wire, at)
            changed[wire] = at
        level.update(changes)
        masks.append((at, sum((not level[w]) << i for i, w in enumerate("ABC"))))
    starts = [start for start, _ in requester.sent] + [float("inf")]
    for i, (what, _, _, wanted) in enumerate(requester.messages):
        end = requester.sent[i][1]
        name = "message %d (%s)" % (i, what)
        reply = [(at, m) for at, m in masks if end < at < starts[i + 1]]
        if wanted is None:
            assert not reply, name + ": an answer to a damaged message"
            continue
        assert reply, name + ": no answer"
        assert TURN[0] <= reply[0][0] - end <= TURN[1], name + ": delay %d" % (reply[0][0] - end)
        assert not any(m & 2 for _, m in reply), name + ": the answer uses B"
        spans = [((m & 1) | (m >> 1 & 2), b - a) for (a, m), (b, _) in zip(reply, reply[1:])]
        assert reply[-1][1] == 0, name + ": the wires stay low"
        coded = decode(spans, 1)
        assert coded is not None, name + ": the answer breaks a rule of the wires"
        assert unpack(coded) == wanted, name + ": wrong bytes"


def run(messages, phase=0, candidate=CANDIDATE):
    requester = Requester(messages)
    trace, _ = play(requester, candidate, "ABC", phase)
    judge(requester, trace)
    return trace


# ---- the rounds ------------------------------------------------------------------------------------------

def chooser(r, mode):
    return {"vary": r.randint, "min": min, "max": max}[mode]


class Round:
    def __init__(self, seed, mode="vary"):
        self.r = random.Random(seed)
        self.pick, self.vary = chooser(self.r, mode), mode == "vary"
        self.state, self.messages = State(), []

    def pause(self):
        return IDLE + (self.r.choice([0, 0, 0, 1, 7, 13, 20, 21, 500, 1470, 5333, 90_000]) if self.vary else 0)

    def payload(self, n):
        return [self.r.choice([0, 255, self.r.randrange(256), self.r.randrange(256)]) for _ in range(n)]

    def add(self, what, spans):
        """What the sheet says decides: the wires are decoded as the device has to do it."""
        coded = decode(spans, 0)
        x = unpack(coded) if coded is not None else None
        self.messages.append((what, spans, self.pause(), self.state.answer(x) if x else None))
        return x

    def good(self, n, unit=None):
        spans = [[m, ns] for m, _, ns in frame(pack(self.payload(n)), self.pick, unit=unit)]
        assert self.add("%d bytes" % n, spans)

    def bad(self, kind, n):
        while True:
            coded = pack(self.payload(n))
            if kind == "check":
                coded[self.r.randrange(len(coded))] ^= 1 << self.r.randrange(8)
            if kind in COUNTS:                          # the check fits, but not the number of bytes
                coded = pack(self.payload(max(COUNTS[kind] - 1, 0)) or [0])[:COUNTS[kind]]
            f = frame(coded, self.pick)
            spans = [[m, ns] for m, _, ns in f]
            if kind != "check" and kind not in COUNTS:
                spans = damage(kind, f, coded, self.r, self.pick)
            got = decode(spans, 0)
            if got is None or unpack(got) is None:               # a changed byte can leave the check as it was
                break
        assert self.add(kind, spans) is None


def forty(seed, mode):
    a = Round(seed, mode)
    bad = dict(zip(a.r.sample(range(2, 40), 12), ("check", "unknown", "short", "timing") * 3))
    sizes = {0: 1, 1: 2, 3: 32, 9: 8, 12: 16}
    for i in range(40):
        n = sizes.get(i, a.r.randint(1, 7))
        a.bad(bad[i], n) if i in bad else a.good(n)
    return a.messages


def harm(seed, mode):
    a = Round(seed, mode)
    for kind in a.r.sample(KINDS, len(KINDS)):
        a.bad(kind, a.r.randint(1, 3))
        a.good(a.r.randint(1, 3))
    return a.messages


def long(seed, mode):
    a = Round(seed, mode)
    for n in (32, 32, 31, 28):
        a.good(n)
        a.bad("check", 32)
    a.messages.pop()
    for x in ([0] * 32, [255] * 32):                    # the fastest bytes there are
        a.payload = lambda n, x=x: x
        a.good(32)
    return a.messages


def pauses(seed, mode):
    """Pauses of milliseconds, after good messages and after damaged ones."""
    a = Round(seed, mode)
    a.pause = lambda: a.r.choice([IDLE, 21_845, 22_000, 1_000_000, a.r.randint(2_000_000, 5_000_000)])
    for kind in ("short", "check", "short", "timing"):
        a.good(2)
        a.bad(kind, 2)
    a.good(1)
    return a.messages


def idle(seed, mode):
    """A good message 19.9 us after a damaged one belongs to it. One after 20.0 us is new."""
    a = Round(seed, mode)
    a.pause = lambda: IDLE
    for i in range(12):
        kind = ("too soon", "too soon after a seal")[i % 2]
        while True:
            coded = pack(a.payload(1))
            spans = damage(kind, frame(coded, a.pick), coded, a.r, a.pick)
            if [0, 19_900] in spans and decode(spans, 0) is None:
                break
        assert a.add(kind, spans) is None
        a.good(1) if i % 3 else a.bad("short", 1)
    a.good(2)
    return a.messages


def limits(seed, unit):
    """For one unit: every kind of run at its limits, and outside, each in a message of its own."""
    a = Round(seed)
    a.pause = lambda: IDLE
    r = a.r
    for lead in (8 * unit, 8 * unit + 7):
        for (m, k) in ((1, 1), (0, 1), (0, 2), (0, 3), (0, 4), (2, 1), (2, 2), (2, 12)):
            # The unit is known to 4 ns from a leader seen at 48 MHz, which is 50 ns in the 12 units of
            # the seal: there REPORT.md promises 160 ns and not 100.
            off = 160 if k == 12 else 100
            for ns in (k * unit, k * unit + 150, k * unit - off, k * unit + 150 + off):
                while True:
                    f = frame(pack([r.randrange(256)]), a.pick, unit=unit)
                    f[0][2] = lead
                    places = [i for i, s in enumerate(f) if i and (s[0], s[1]) == (m, k)]
                    if places:
                        break
                f[r.choice(places)][2] = ns
                a.add("mask %d for %d units: %d ns, leader %d" % (m, k, ns, lead), [[m, ns] for m, _, ns in f])
    return a.messages


# ---- tests ------------------------------------------------------------------------------------------------

def test_the_sheet_and_this_file_agree():
    """The printed request, bit for bit, and the state after it."""
    edges = [e.split("/") for e in SHEET.split()[1:]]
    spans = [["-AB".index(w), int(b[0]) - int(t)] for (t, w), b in zip(edges, edges[1:])]
    assert spans == [[m, ns] for m, _, ns in frame(pack([0x35, 0xCA]), min)]
    assert decode(spans, 0) == [0xCA, 0x35, 0x70]
    state = State()
    assert state.answer([0x35, 0xCA]) == [0x15, 0x8A] and state.s == [1, 2, 4, 8, 16, 21, 138, 128]
    assert pack([0x15, 0x8A]) == [0x8A, 0x15, 0x30]


def test_the_worked_exchange():
    spans = [[m, ns] for m, _, ns in frame(pack([0x35, 0xCA]), min)]
    run([("the sheet", spans, IDLE, [0x15, 0x8A])])


def test_every_damage_and_then_a_good_message():
    run(harm(1, "vary"), 7)


ROUNDS = {"forty": forty, "harm": harm, "long": long, "pauses": pauses, "idle": idle, "limits": limits}


def main():
    if len(sys.argv) == 1:
        test_the_sheet_and_this_file_agree()
        test_the_worked_exchange()
        print("PASS the worked exchange")
        run(forty(1, "vary")[:12], 7)
        print("PASS 12 requests")
        return 0
    name, seed, mode, phase = sys.argv[1], int(sys.argv[2]), sys.argv[3], int(sys.argv[4])
    messages = ROUNDS[name](seed, int(mode) if name == "limits" else mode)
    try:
        trace = run(messages, phase)
    except (AssertionError, RuntimeError) as error:
        print("FAIL", *sys.argv[1:], error)
        return 1
    print("PASS", *sys.argv[1:], "%d messages, %d silent, %d edges" % (
        len(messages), sum(m[3] is None for m in messages), len(trace)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
