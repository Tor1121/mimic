"""Test of candidate.py for Pine Comet, written from the sheet alone.

    python3 test_candidate.py                       the example of the sheet, then the standard runs
    python3 test_candidate.py SUITE [options]       SUITE: example, standard, damage, edges, dense, receipts, releases, fuzz, records,
                                                    pauses, all
        --mode vary|min|max    --seed N    --phase NS    --jobs N    --verbose

It needs the repository of the chip. Set MIMIC to its directory, or keep it in ./mimic, ../mimic
or in a directory above. INVENTED_VERILOG=1 also runs the chip's Verilog. With pytest a short
selection runs.

Nothing here imports candidate.py. The requester sends the cases one after another. If an answer
is right it sends the receipt that the case asks for. The judge then looks only at the recorded wires.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import os
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
for root in [Path(os.environ.get("MIMIC", HERE / "mimic")), *(p / "mimic" for p in HERE.parents), *HERE.parents]:
    if (root / "verif/invented/play.py").is_file():
        sys.path.insert(0, str(root / "verif/invented"))
        break
else:
    raise SystemExit("the repository of the chip was not found: set MIMIC")
from play import play  # noqa: E402

CANDIDATE = HERE / "candidate.py"
IDLE = 22000
LEADER, CLOSE = {0: 1, 1: 2, 2: 4}, {0: 5, 1: 10, 2: 9}

# ------------------------------------------------------------------ bytes, as on page 2


def check_byte(x, d):
    c = 221 - 43 * d
    for j, a in enumerate(x):
        c = ((c * 17 + a * 11 + j) ^ (c >> 3) ^ (a << 2)) & 255
    return c


def coded_bytes(x, d):
    return x[::2] + [check_byte(x, d)] + x[1::2]


def operation(s, x):
    y = []
    for a in x:
        i = (s[0] + a) % 4
        y.append((s[i] ^ a ^ s[-1]) & 255)
        s = [(s[i] + a) & 255] + s[:i] + s[i + 1:]
    return s, y


def receipt_payload(x, y):
    return [(x[0] + 9 * y[-1] + y[0]) % 256]


def after_receipt(s, z):
    k = z[0] % len(s)
    s = s[k:] + s[:k]
    s[0] ^= z[0]
    return s


# ------------------------------------------------------------------ runs, as on page 1

def orbit(v):
    return [((v >> i) | (v << (8 - i))) & 255 for i in range(8)]


NECKLACES = sorted({min(orbit(v)) for v in range(256)})


def byte_to_runs(b, j, p, d):
    r = (p // 16 + j + d) % 4
    t = orbit(b ^ (r * 85))
    u = min(t)
    h, i = NECKLACES.index(u), t.index(u)
    return [(1 + h % 6, 1 + h // 6), (7 + i, 1 + bin(u).count("1") % 6)]


def words_of(data, d):
    return [byte_to_runs(b, j, data[j - 1] if j else 0, d) for j, b in enumerate(data)]


def turned(word, j, x):
    n = len(x)
    h = x[(j * j) % n] ^ (j + n)
    return [(1 + (m - 1 + h) % 14, k) for m, k in word]


def body(words):
    """(mask, k) from the gap to the last delimiter."""
    return [(0, 2)] + [run for w in words for run in (*w, (15, 7))]


def frame(pattern, d, pick, leader=None, close=None):
    """(mask, ns) of a whole frame. An item with a third value has that width in ns, not k."""
    length = pick(3600, 3719) if leader is None else leader
    u = min(max(length, 3600), 3719) // 12
    spans = [(LEADER[d], length)]
    for item in pattern:
        m, k = item[:2]
        spans.append((m, item[2] if len(item) > 2 else pick(k * u, k * u + 55)))
    return spans + [(CLOSE[d], pick(4200, 4290) if close is None else close)]


def joined(spans):
    """Two runs with the same mask are one run on the wires."""
    result = []
    for m, ns in spans:
        if result and result[-1][0] == m:
            ns += result.pop()[1]
        result.append((m, ns))
    return result


def read_frame(spans, d, x=None):
    """The payload of a frame without repairs, or an error. x: the request, for an answer."""
    (m, length), *inner, (close, held) = spans
    assert m == LEADER[d] and 3600 <= length <= 3719, "leader"
    assert close == CLOSE[d] and 4200 <= held <= 4290, "closing mask"
    u = length // 12

    def is_run(span, mask, k):
        return span[0] == mask and k * u <= span[1] <= k * u + 55
    assert is_run(inner[0], 0, 2), "gap"
    inner = inner[1:]
    assert len(inner) % 3 == 0, "records"
    data = []
    for j in range(len(inner) // 3):
        a, b, stop = inner[3 * j:3 * j + 3]
        assert is_run(stop, 15, 7), "delimiter"
        found = []
        for v in range(256):
            w = byte_to_runs(v, j, data[-1] if data else 0, d)
            if x is not None:
                w = turned(w, j, x)
            if is_run(a, *w[0]) and is_run(b, *w[1]):
                found.append(v)
        assert len(found) == 1, "record %d" % j
        data += found
    assert 2 <= len(data) <= 33, "length"
    half = len(data) // 2
    result = [0] * (len(data) - 1)
    result[::2], result[1::2] = data[:half], data[half + 1:]
    assert check_byte(result, d) == data[half], "check"
    return result


# ------------------------------------------------------------------ cases

class Case:
    """One request, what must happen, and the receipt that follows."""

    def __init__(self, name, x=None, pattern=None, leader=None, close=None, spans=None, receipt="ok", idle=None):
        self.name, self.x, self.receipt, self.idle = name, x, receipt, idle
        self.pattern, self.leader, self.close, self.spans = pattern, leader, close, spans

    def request(self, pick):
        if self.spans is not None:
            return joined(self.spans(pick) if callable(self.spans) else self.spans)
        pattern = self.pattern if self.pattern is not None else body(words_of(coded_bytes(self.x, 0), 0))
        return joined(frame(pattern, 0, pick, self.leader, self.close))


def good(x, name="good", **more):
    return Case("%s, %d bytes" % (name, len(x)), x, **more)


def repaired(r, x):
    """A legal way to the same list of words, with damage that is edited away."""
    words = words_of(coded_bytes(x, 0), 0)

    def junk():
        how = r.randrange(6)
        a, b = byte_to_runs(r.randrange(256), 0, 0, 0)
        if how == 0:
            return [(a[0], 1, 480), b]
        if how == 1:
            return [a, (b[0], 1, 480)]
        if how == 2:
            return [b, a]
        if how == 3:
            return [a]
        if how == 4:
            return [(m, r.randint(1, 9)) for m in r.sample(range(1, 15), r.randint(3, 6))]
        return [a, b]
    pattern, kept, j = [(0, 2)], [], 0          # kept: how many right words are there
    while j < len(words):
        how = r.randrange(4) if r.random() < .6 or len(words) < 4 else 3
        if how == 0:                            # a wrong record, replaced once or more
            pattern += junk() + [(15, 7)]
            for _ in range(r.randrange(3)):
                pattern += junk() + [(15, 9)]
            pattern += words[j] + [(15, 9)]
            j += 1
        elif how == 1 and j + 1 < len(words):   # the second of a pair first
            pattern += words[j + 1] + [(15, 7)] + words[j] + [(15, 8)]
            j += 2
        elif how == 2 and j + 1 < len(words):   # as in the example
            pattern += junk() + [(15, 7)] + words[j] + [(15, 8)] + words[j + 1] + [(15, 9)]
            j += 2
        else:
            pattern += words[j] + [(15, 7)]
            j += 1
    return Case("repaired, %d bytes" % len(x), x, pattern)


def some(r, n):
    return [r.randrange(256) for _ in range(n)]


def standard(seed):
    """40 requests in the manner of the practice tests, which come with the repository."""
    r = random.Random(seed)
    cases = []
    lengths = {0: 1, 1: 2, 3: 32, 5: 3, 6: 4, 8: 9, 9: 8, 12: 16, 24: 32, 28: 1, 35: 1, 39: 5}
    slots = set(range(40)) - {*lengths, 16, 32}
    bad = dict(zip(r.sample(sorted(slots), 12), ["check", "leader", "short", "missing", "width"] * 3))
    for i in range(40):
        x = some(r, lengths.get(i, r.randint(1, 7)))
        x = {5: [0, 255, 0], 9: [0x55, 0xAA] * 4}.get(i, x)
        if i in bad:
            cases.append(damaged(r, x, bad[i]))
        elif i in (1, 8, 16, 24, 32, 39):
            cases.append(repaired(r, x))
        else:
            cases.append(good(x))
    return cases


def damaged(r, x, how):
    words = words_of(coded_bytes(x, 0), 0)
    pattern = body(words)
    more = {}
    if how == "check":
        data = coded_bytes(x, 0)
        data[(len(x) + 1) // 2] ^= 1 << r.randrange(8)
        pattern = body(words_of(data, 0))
    elif how == "leader":
        more["leader"] = r.choice([500, 3000, 3500, 3819, 4000, 4245, 6000, 10000])
    elif how == "short":
        cut = r.randrange(2, len(pattern) + 1)
        return Case("short after %d runs" % cut, spans=lambda pick: frame(pattern, 0, pick)[:cut + 1])
    elif how == "missing":
        k = r.choice((8, 9))
        pattern = [(0, 2)] + words[0] + [(15, k)] + [q for w in words[1:] for q in (*w, (15, 7))]
    elif how == "width":
        at = r.choice([1, 2, r.randrange(1, len(pattern))])
        pattern[at] = (pattern[at][0], 1, 480)
    return Case("damaged: %s, %d bytes" % (how, len(x)), pattern=pattern, **more)


def damage(seed):
    """Every kind of damage, each followed by a good request."""
    r = random.Random(seed)
    cases = []

    def bad(name, **more):
        cases.append(Case("damaged: " + name, **more))
        cases.append(good(some(r, r.randint(1, 3)), "after " + name))
    for _ in range(3):
        for how in ("check", "leader", "short", "missing", "width"):
            cases.append(damaged(r, some(r, r.randint(1, 4)), how))
            cases.append(good(some(r, r.randint(1, 3)), "after " + how))
    x = some(r, 3)
    ws = words_of(coded_bytes(x, 0), 0)
    whole = body(ws)

    def cut_out(at, *instead):
        return whole[:at] + list(instead) + whole[at + 1:]
    for wrong in (300, 480, 800, 2000):
        bad("gap of %d" % wrong, pattern=cut_out(0, (0, 2, wrong)))
    for held in (3600, 4100, 4390, 5500):
        bad("closing mask of %d" % held, x=None, pattern=whole, close=held)
    for m in (1, 2, 4, 7, 9, 10, 13):
        bad("closing mask %d" % m, spans=lambda pick, m=m: frame(whole, 0, pick)[:-1] + [(m, pick(4200, 4290))])
    for m in (2, 3, 4, 5, 9, 15):
        bad("leader mask %d" % m, spans=lambda pick, m=m: [(m, pick(3600, 3719))] + frame(whole, 0, pick)[1:])
    for k in (1, 2, 3, 4, 5, 6, 10, 11, 14):
        bad("delimiter of %d U" % k, pattern=cut_out(6, (15, k)))
        bad("last delimiter of %d U" % k, pattern=whole[:-1] + [(15, k)])
    for wrong in (1900, 2000, 2280, 2580, 2936, 4000, 8000):
        bad("delimiter of %d ns" % wrong, pattern=cut_out(3, (15, 7, wrong)), leader=3600)
    for k in (8, 9):
        bad("only record with %d U" % k, pattern=[(0, 2)] + ws[0] + [(15, k)])
    for at in (1, 2, 3, 4, 5):
        bad("idle before run %d" % at, pattern=whole[:at] + [(0, 2)] + whole[at:])
        bad("idle for run %d" % at, pattern=cut_out(at, (0, 2)))
    bad("idle that is edited away", pattern=[(0, 2), ws[0][0], (0, 2), ws[0][1], (15, 7)] +
        [q for i, w in enumerate(ws) for q in (*w, (15, 7 if i else 9))])
    bad("bad delimiter that is edited away", pattern=[(0, 2), *ws[1], (15, 7, 2000)] +
        [q for i, w in enumerate(ws) for q in (*w, (15, 7 if i else 9))])
    bad("one coded byte", pattern=body(ws[:1]))
    bad("no coded byte", pattern=[(0, 2)])
    bad("no gap, no body", spans=lambda pick: [(1, pick(3600, 3719))])
    bad("a leader and a gap", spans=lambda pick: [(1, pick(3600, 3719)), (0, 640), (3, 330)])
    bad("no last delimiter", pattern=whole[:-1])
    bad("one run at the end", pattern=whole + [ws[0][0]])
    bad("two runs at the end", pattern=whole + ws[0])
    bad("empty record", pattern=[(0, 2), (15, 7)] + whole[1:])
    for name, w in (("one run", [ws[1][0]]), ("other single run", [ws[1][1]]), ("three runs", ws[1] + [(3, 1)]),
                    ("three runs, last class twice", [ws[1][0], (8, 1), (9, 1)]),
                    ("three runs, first class twice", [(1, 1), (2, 1), ws[1][1]]),
                    ("runs in the wrong order", ws[1][::-1]), ("two of the first kind", [(1, 2), (2, 2)]),
                    ("two of the second kind", [(9, 2), (12, 3)]), ("7, then 3", [(7, 5), (3, 1)]),
                    ("7, then 2", [(7, 7), (2, 1)]), ("7, then 1", [(7, 10), (1, 1)]),
                    ("run of 7 U", [(ws[1][0][0], 7), ws[1][1]]), ("second run of 8 U", [ws[1][0], (ws[1][1][0], 8)]),
                    ("run of 14 U", [(5, 14), ws[1][1]]), ("popcount that is wrong", [ws[1][0], (ws[1][1][0], ws[1][1][1] % 6 + 1)]),
                    ("rotation that is not the first", [(1, 1), (8, 1)])):
        bad(name, pattern=body([ws[0], w, *ws[2:]]))
        cases.append(Case("edited away: " + name, x, [(0, 2), *ws[0], (15, 7), *w, (15, 7), *ws[1], (15, 9)] +
                          [q for v in ws[2:] for q in (*v, (15, 7))]))
    for cut in range(2, len(whole) + 1):
        bad("stops after %d runs" % cut, spans=lambda pick, cut=cut: frame(whole, 0, pick)[:cut + 1])
    longest = some(r, 33)
    bad("34 coded bytes", pattern=body(words_of(coded_bytes(longest, 0), 0)))
    bad("34 records, 33 bytes left over", pattern=body(words_of(coded_bytes(some(r, 32), 0), 0)) + ws[0] + [(15, 7)])
    return cases


def edges(seed):
    """Widths 100 ns outside of their limits, for each k and each place, at both ends of U."""
    r = random.Random(seed)
    cases = []
    by_k = [{}, {}]
    for b in range(256):
        for place, (_, k) in enumerate(byte_to_runs(b, 0, 0, 0)):
            by_k[place].setdefault(k, b)
    for length in (3600, 3611, 3650, 3672, 3708, 3719):
        u = length // 12
        for place in (0, 1):
            for k in range(1, 7):
                if (length in (3611, 3650, 3672, 3708)) and k not in (1, 6):
                    continue
                x = [by_k[place][k]]
                pattern = body(words_of(coded_bytes(x, 0), 0))
                assert pattern[1 + place][1] == k
                for low in (True, False):
                    width = k * u - 100 if low else k * u + 155
                    cases.append(Case("L %d, run %d of %d U: %d ns" % (length, place + 1, k, width), leader=length,
                                      pattern=pattern[:1 + place] + [(pattern[1 + place][0], k, width)] + pattern[2 + place:]))
                    width = k * u if low else k * u + 55
                    cases.append(Case("L %d, run %d of %d U: legal %d ns" % (length, place + 1, k, width), x, leader=length,
                                      pattern=pattern[:1 + place] + [(pattern[1 + place][0], k, width)] + pattern[2 + place:]))
        x = some(r, 1)
        ws = words_of(coded_bytes(x, 0), 0)
        for k, pattern in ((7, body(ws)), (9, [(0, 2), (3, 2), (15, 7), *ws[0], (15, 9), *ws[1], (15, 7)]),
                           (8, [(0, 2), *ws[1], (15, 7), *ws[0], (15, 8)])):
            at = pattern.index((15, k))
            for name, width in (("low", k * u - 100), ("high", k * u + 155), ("legal", k * u), ("legal", k * u + 55)):
                cases.append(Case("L %d, delimiter of %d U: %s %d ns" % (length, k, name, width), x if name == "legal" else None,
                                  pattern[:at] + [(15, k, width)] + pattern[at + 1:], leader=length))
        for name, width in (("low", 2 * u - 100), ("high", 2 * u + 155), ("legal", 2 * u), ("legal", 2 * u + 55)):
            cases.append(Case("L %d, gap: %s %d ns" % (length, name, width), x if name == "legal" else None,
                              [(0, 2, width)] + body(ws)[1:], leader=length))
    for held in (4100, 4200, 4290, 4390):
        ok = 4200 <= held <= 4290
        cases.append(Case("closing mask of %d" % held, x if ok else None, body(ws), close=held))
    for length in (3500, 3819):
        cases.append(Case("leader of %d" % length, None, body(ws), leader=length))
    r.shuffle(cases)
    return cases


def dense(seed):
    """The most records in the shortest time, and long repairs."""
    r = random.Random(seed)
    cases = [good([0]), good([0] * 32), good([255] * 32), good([0, 255] * 16), good(list(range(32)))]
    shortest = []                                       # coded bytes that all take 9 U
    p = 0
    for j in range(33):
        shortest.append((p // 16 + j) % 4 * 85)
        p = shortest[-1]
    cases.append(Case("33 records of 9 U, wrong check", pattern=body(words_of(shortest, 0))))
    x = some(r, 32)
    ws = words_of(coded_bytes(x, 0), 0)
    cases.append(Case("every record sent three times", x, [(0, 2)] + [q for w in ws for q in (
        *byte_to_runs(0, 0, 0, 0), (15, 7), *byte_to_runs(0, 0, 0, 0), (15, 9), *w, (15, 9))]))
    cases.append(Case("records in pairs", x, [(0, 2)] + [q for j in range(0, 32, 2) for q in (
        *ws[j + 1], (15, 7), *ws[j], (15, 8))] + [*ws[32], (15, 7)]))
    # insertions before the last record: the last one comes first
    cases.append(Case("the last record first", x, [(0, 2), *ws[32], (15, 7)] + [q for w in ws[:32] for q in (*w, (15, 8))]))
    for n in (2, 3, 4, 5, 6, 7, 8, 9, 15, 16, 17, 31, 32):
        cases.append(good(some(r, n)))
    return cases


def releases(seed):
    """Low for a long time after a wrong leader, and let go at every clock of the loops that watch for it. The next
    request comes after exactly 22000 ns."""
    r = random.Random(seed)
    cases = []
    for extra in range(130):
        cases.append(Case("let go after %d ns" % (4000 + extra * 21), idle=IDLE, spans=lambda pick, extra=extra: [
            (1, 6000), (0, 620), (3, 4000 + extra * 21)]))
        cases.append(good(some(r, 1), "after it", idle=IDLE))
    return cases


def read_request(spans):
    """The payload of any request, repairs included, or None. `spans` ends with the release to idle that counts."""
    if len(spans) < 3 or spans[0][0] != 1 or not 3600 <= spans[0][1] <= 3719:
        return None
    u = spans[0][1] // 12

    def k_of(ns):
        return next((k for k in range(1, 10) if k * u <= ns <= k * u + 55), None)
    if spans[-1][0] != 5 or not 4200 <= spans[-1][1] <= 4290 or spans[1][0] != 0 or k_of(spans[1][1]) != 2:
        return None
    kept, word = [], []
    for m, ns in spans[2:-1]:
        if m == 0:
            return None
        if m != 15:
            word.append((m, k_of(ns)))
            continue
        k = k_of(ns)
        if k not in (7, 8, 9) or not word or k > 7 and not kept:
            return None
        if k == 7:
            kept.append(word)
        elif k == 8:
            kept.insert(len(kept) - 1, word)
        else:
            kept[-1] = word
        word = []
    if word or not 2 <= len(kept) <= 33:
        return None
    data = []
    for j, w in enumerate(kept):
        found = [v for v in range(256) if byte_to_runs(v, j, data[-1] if data else 0, 0) == w]
        if len(found) != 1:
            return None
        data += found
    half = len(data) // 2
    x = [0] * (len(data) - 1)
    x[::2], x[1::2] = data[:half], data[half + 1:]
    return x if check_byte(x, 0) == data[half] else None


def fair(spans):
    """Is every width legal or at least 100 ns away from everything that is?"""
    u = spans[0][1] // 12
    for i, (m, ns) in enumerate(spans[1:], 1):
        if ns < 250:
            return False
        for k in range(1, 10):
            if k * u - 100 < ns < k * u or k * u + 55 < ns < k * u + 155:
                return False
        if (m == 5 and (i + 1 == len(spans) or spans[i + 1][0] == 0)) and (4100 < ns < 4200 or 4290 < ns < 4390):
            return False
    return True


def fuzz(seed):
    """Repaired requests with one or two random changes. read_request() says what they are worth."""
    r = random.Random("fuzz %s" % seed)
    cases, worth = [], 0
    while len(cases) < 120:
        x = some(r, r.randint(1, 5))
        base = repaired(r, x).pattern if r.random() < .7 else body(words_of(coded_bytes(x, 0), 0))
        length = r.choice([3600, 3719, r.randint(3600, 3719)])
        u = length // 12
        pattern = [[m, *rest] for m, *rest in base]
        for _ in range(r.randint(0, 2)):
            at = r.randrange(len(pattern))
            how = r.randrange(6)
            if how == 0:
                pattern[at][0] = r.randrange(1, 16)
            elif how == 1:
                k = r.randint(1, 9)
                pattern[at] = [pattern[at][0], 1, r.randint(k * u + 155, (k + 1) * u - 100)]
            elif how == 2:
                pattern[at] = [pattern[at][0], r.randint(1, 9)]
            elif how == 3 and len(pattern) > 2:
                del pattern[at]
            elif how == 4:
                pattern.insert(at, [r.randrange(1, 16), r.randint(1, 9)])
            elif at + 1 < len(pattern):
                pattern[at], pattern[at + 1] = pattern[at + 1], pattern[at]
        spans = joined(frame(pattern, 0, r.choice((r.randint, min, max)), leader=length))
        if spans[1][0] != 0 or not fair(spans):
            continue
        value = read_request(spans)
        if value is None and worth * 3 < len(cases):        # keep a third of them right
            continue
        worth += value is not None
        cases.append(Case("fuzz %d of seed %s" % (len(cases), seed), value, spans=spans))
    return cases


def pauses(seed):
    """Idle for 22000 ns and up to 120 clocks more, clock by clock, then a request with all three delimiters. Six of
    them come after a wrong record whose length grows clock by clock too. So a clock lost in a waiting loop of the chip shows."""
    r = random.Random("pauses %s" % seed)
    cases = []
    for extra in range(120):
        for length in (3600, 3719, r.randint(3601, 3718)):
            x = some(r, 1)
            first, last = words_of(coded_bytes(x, 0), 0)
            pattern = [(0, 2)]
            for k, turn in ((7, extra), *((9, extra * n % 120) for n in (1, 37, 49, 71, 83))):
                pattern += [(r.randint(1, 3), 1), (r.randint(4, 6), 1, 1500 + 21 * turn), (15, k)]
            cases.append(Case("pause of %d ns, leader of %d ns" % (IDLE + extra * 21, length), x, leader=length, idle=IDLE + extra * 21,
                              pattern=pattern + [*last, (15, 9), *first, (15, 8)], receipt=r.choice(("ok", "none"))))
    return cases


def records(seed):
    """Requests for [255] and [0] whose first record is replaced by other runs with legal widths. A chip that takes a
    wrong record for one of these bytes, for example because its table is empty there, answers."""
    r = random.Random("records %s" % seed)
    codes = [byte_to_runs(v, 0, 0, 0) for v in range(256)]
    cases = []
    while len(cases) < 300:
        w = []
        for _ in range(r.choice((1, 2, 2, 2, 2, 3))):
            w.append((r.choice([m for m in range(1, 15) if not w or m != w[-1][0]]), r.randint(1, 7)))
        x = [r.choice((0, 255))]
        value = [codes.index(w)] if w in codes else None
        pattern = body([w, words_of(coded_bytes(x, 0), 0)[1]])
        cases.append(Case("record %s for %d" % (w, x[0]), x if value == x else None, pattern))
    return cases


RECEIPTS = ("none", "wrong", "check", "short", "late", "early", "width", "idle", "leader", "mask", "close",
            "close mask", "three", "one", "repair", "long gap")


def receipts(seed):
    """Receipts that do not count, or that never come: the state must not follow them."""
    r = random.Random(seed)
    cases = []
    for how in RECEIPTS:
        cases.append(good(some(r, r.randint(1, 5)), "receipt: " + how, receipt=how))
        cases.append(good(some(r, r.randint(1, 5)), "after it"))
    return cases


def receipt_spans(how, z, pick):
    """(delay, runs, does it count?)"""
    data = coded_bytes(z, 2)
    ws = words_of(data, 2)
    delay = pick(800, 12400)
    if how == "ok":
        return delay, frame(body(ws), 2, pick), True
    if how == "none":
        return None, [], False
    if how == "wrong":
        ws = words_of(coded_bytes([z[0] ^ 4], 2), 2)
    if how == "check":
        ws = words_of([data[0], data[1] ^ 16], 2)
    if how == "three":
        ws = words_of([*data, 7], 2)
    if how == "one":
        ws = ws[:1]
    spans = frame(body(ws), 2, pick)
    if how == "short":
        spans = spans[:6]
    if how == "late":
        delay = 12500
    if how == "early":
        delay = 700
    if how == "width":
        spans[2] = (spans[2][0], 480)
    if how == "idle":
        spans[3:3] = [(0, 620)]
    if how == "leader":
        spans[0] = (4, 3500)
    if how == "mask":
        spans[0] = (1, spans[0][1])
    if how == "close":
        spans[-1] = (9, 4100)
    if how == "close mask":
        spans[-1] = (1, spans[-1][1])
    if how == "long gap":
        spans[1] = (0, 900)
    if how == "repair":
        spans = frame([(0, 2), (3, 2), (15, 7), *ws[0], (15, 9), *ws[1], (15, 7)], 2, pick)
    return delay, spans, False


# ------------------------------------------------------------------ the requester


class Requester:
    def __init__(self, cases, seed=0, mode="vary"):
        r = random.Random("wires %s" % seed)
        self.pick = {"vary": r.randint, "min": min, "max": max}[mode]
        self.mode, self.cases, self.log = mode, list(cases), []
        self.queue, self.low, self.bus = [], 0, 0       # (time, mask) still to come, own mask, all masks
        self.state = [21, 34, 55, 89]
        self.phase, self.at, self.spans, self.last = "idle", self.pause(0), [], 0

    def pause(self, now):
        idle = self.cases[len(self.log)].idle if len(self.log) < len(self.cases) else None
        return now + (idle or (IDLE if self.mode != "vary" or self.pick(0, 1) else self.pick(IDLE, IDLE + 9000)))

    def send(self, at, spans):
        self.queue = []
        for mask, ns in spans:
            self.queue.append((at, mask))
            at += ns
        self.queue.append((at, 0))
        self.at = self.queue[0][0]

    def step(self, now, changes, wake):
        drive = {}
        if wake and now == self.at:
            if not self.queue and self.phase in ("idle", "answer"):
                if len(self.log) == len(self.cases):
                    self.at = None
                    return {}, None
                case = self.cases[len(self.log)]
                if case.x is not None:
                    self.state, y = operation(self.state, case.x)
                    self.expected = y
                self.log.append((case, None if case.x is None else y))
                self.phase = "request"
                self.send(now, case.request(self.pick))
            _, mask = self.queue.pop(0)
            for i, w in enumerate("ABCD"):
                if (mask ^ self.low) >> i & 1:
                    drive[w] = 0 if mask >> i & 1 else None
            self.low = mask
            self.at = self.queue[0][0] if self.queue else None
        if changes:
            before = self.bus
            for w, v in changes.items():
                bit = 1 << "ABCD".index(w)
                self.bus = self.bus & ~bit if v else self.bus | bit
            if self.phase == "answer":
                if before or self.spans:
                    self.spans.append((before, now - self.last))
                elif not self.spans:
                    self.spans = [None]
            self.last = now
            if not self.queue and not self.bus and self.at is None or self.phase == "answer" and not self.queue:
                self.at = self.quiet(now)
        return drive, self.at

    def quiet(self, now):
        """The wires changed and nothing of ours is under way. When do we act next?"""
        if self.bus:
            return None
        if self.phase == "request":
            case, y = self.log[-1]
            self.phase, self.spans = ("answer", []) if y is not None else ("idle", [])
        elif self.phase == "answer":
            case, y = self.log[-1]
            try:
                right = read_frame(self.spans[1:], 1, case.x) == y
            except (AssertionError, ValueError, IndexError):
                right = False
            if right:
                z = receipt_payload(case.x, y)
                delay, spans, counts = receipt_spans(case.receipt, z, self.pick)
                if counts:
                    self.state = after_receipt(self.state, z)
                self.phase = "receipt"
                if spans:
                    self.send(now + delay, spans)
                    return self.at
        if self.phase == "receipt":
            self.phase = "idle"
        return self.pause(now)


# ------------------------------------------------------------------ the judge


def judge(trace, end, log):
    """Reads the wires alone. A list of (case, what is wrong), and the delays of the answers."""
    delays = []
    faults, groups, spans, mask, last, edge = [], [], [], 0, 0, {}
    for t, changes in trace:
        for w, v in changes.items():
            if t - edge.get(w, -250) < 250:
                faults.append(("wire " + w, "two edges in %d ns at %d" % (t - edge[w], t)))
            edge[w] = t
        if mask == 0 and t - last >= IDLE:
            spans = []
            groups.append((t, spans))
        else:
            spans.append((mask, t - last))
        for w, v in changes.items():
            bit = 1 << "ABCD".index(w)
            mask = mask & ~bit if v else mask | bit
        last = t
    if mask or end - last < IDLE:
        faults.append(("end", "the wires are not idle"))
    if len(groups) != len(log):
        faults.append(("groups", "%d instead of %d" % (len(groups), len(log))))
    for (t, spans), (case, y, sent, receipt) in zip(groups, log):
        if spans[:len(sent)] != sent:
            faults.append((case.name, "the request at %d was disturbed" % t))
            continue
        rest = spans[len(sent):]
        if y is None:
            if rest:
                faults.append((case.name, "an answer to a damaged request at %d" % t))
            continue
        if not rest:
            faults.append((case.name, "no answer to the request at %d" % t))
            continue
        delays.append(rest[0][1])
        extra = 110 * (len(case.x) % 5)
        if not 1050 + extra <= rest[0][1] <= 12900 + extra:
            faults.append((case.name, "delay of %d ns" % rest[0][1]))
        cut = next((i + 1 for i, (m, ns) in enumerate(rest) if m == 10 and ns >= 4100), len(rest))
        try:
            got = read_frame(rest[1:cut], 1, case.x)
            if got != y:
                faults.append((case.name, "the answer is %s, not %s" % (bytes(got).hex(), bytes(y).hex())))
        except (AssertionError, ValueError, IndexError) as error:
            faults.append((case.name, "the answer at %d: %s" % (t, error)))
        if rest[cut:] != receipt:
            faults.append((case.name, "unexpected activity after the answer"))
    return faults, delays


class Recorded(Requester):
    """Notes what it sent, for the judge."""

    def __init__(self, *args):
        self.sent = []
        super().__init__(*args)

    def send(self, at, spans):
        super().send(at, spans)
        if self.phase == "request":
            self.sent.append([spans, []])
        else:
            self.sent[-1][1] = [(0, at - self.last)] + spans


def run(cases, seed=0, mode="vary", phase=0, verbose=False):
    requester = Recorded(cases, seed, mode)
    trace, end = play(requester, CANDIDATE, "ABCD", phase, limit=2_000_000_000)
    log = [(case, y, *sent) for (case, y), sent in zip(requester.log, requester.sent)]
    faults, delays = judge(trace, end, log)
    if len(log) != len(cases):
        faults.append(("requester", "only %d of %d requests" % (len(log), len(cases))))
    if verbose:
        for case, *_ in log:
            print("   ", case.name)
    return faults, len(cases), len(trace), delays


SUITES = {"standard": standard, "damage": damage, "edges": edges, "dense": dense, "receipts": receipts, "releases": releases, "fuzz": fuzz, "records": records, "pauses": pauses}


def job(task):
    suite, seed, mode, phase, verbose = task
    return task, run(SUITES[suite](seed), seed, mode, phase, verbose)


# ------------------------------------------------------------------ the example of the sheet

EXAMPLE = """
22000/A 25600/- 26200/ABC 26680/CD 28180/ABCD 30280/B 31180/ABD 32380/ABCD 34780/C
35680/ABC 37180/ABCD 39880/AC 44080/-
45240/B 48840/- 49440/AD 50940/CD 52440/ABCD 54540/BD 55140/AB 56640/ABCD 58740/BD 62940/-
63740/C 67340/- 67940/AB 69140/ABC 70640/ABCD 72740/A 74240/ABC 76040/ABCD 78140/AD 82340/-
"""


def example():
    """This file and the sheet agree on the printed trace. Then the candidate answers it."""
    printed = [(int(t), sum(1 << "ABCD".index(c) for c in pins if c != "-"))
               for t, pins in (item.split("/") for item in EXAMPLE.split())]
    ends = [i for i, (_, m) in enumerate(printed) if not m and (i + 1 == len(printed) or printed[i + 1][1] in (2, 4))
            and printed[i - 1][1] in (5, 10, 9)]
    parts, start = [], 0
    for e in ends:
        part = printed[start:e + 1]
        parts.append([(m, part[i + 1][0] - t) for i, (t, m) in enumerate(part[:-1])])
        start = e + 1
    request, reply, receipt = parts
    s, y = operation([21, 34, 55, 89], [0x91])
    assert y == [0xFF] and s == [200, 21, 34, 89] and coded_bytes([0x91], 0) == [0x91, 0xB7]
    assert read_frame(reply, 1, [0x91]) == y and coded_bytes(y, 1) == [0xFF, 0x2D]
    z = receipt_payload([0x91], y)
    assert z == [0x87] and read_frame(receipt, 2) == z and after_receipt(s, z) == [222, 200, 21, 34]
    words = words_of([0x91, 0xB7], 0)
    pattern = [(0, 2), (7, 1, 480), (12, 5), (15, 7), *words[0], (15, 8), *words[1], (15, 9)]
    assert frame(pattern, 0, min) == request
    return run([Case("the example", [0x91], spans=request), good([1, 2, 3], "after it")], mode="min")


def test_example():
    assert not example()[0]


def test_standard():
    assert not run(standard(1), 1)[0]


def test_receipts():
    assert not run(receipts(1), 1)[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("suite", nargs="?", choices=("example", *SUITES, "all"))
    parser.add_argument("--mode", choices=("vary", "min", "max"), action="append")
    parser.add_argument("--seed", type=int, action="append")
    parser.add_argument("--phase", type=int, action="append")
    parser.add_argument("--jobs", type=int, default=os.cpu_count())
    parser.add_argument("--verbose", action="store_true")
    a = parser.parse_args()
    failed = 0

    def report(name, result):
        nonlocal failed
        faults, cases, events, delays = result
        failed += bool(faults)
        print("FAIL" if faults else "PASS", name, "%d requests, %d events, answers after %d to %d ns" % (
            cases, events, min(delays, default=0), max(delays, default=0)), flush=True)
        for fault in faults[:20]:
            print("    %s: %s" % fault, flush=True)
    if a.suite in (None, "example", "all"):
        report("example", example())
    names = {None: ["standard"], "example": [], "all": list(SUITES)}.get(a.suite, [a.suite])
    tasks = [(name, seed, mode, phase, a.verbose) for name in names for seed in a.seed or [1]
             for mode in a.mode or ["vary", "min", "max"] for phase in a.phase or [0]]
    with ProcessPoolExecutor(a.jobs) as pool:
        for (name, seed, mode, phase, _), result in pool.map(job, tasks):
            report("%s, seed %d, %s, phase %d" % (name, seed, mode, phase), result)
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())
