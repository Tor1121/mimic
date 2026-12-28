"""Build only the selected declarations from the SHA-checked public corpus."""
from collections import namedtuple
from pathlib import Path
from random import Random
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "public"))
import corpus

IDS = (4, 5, 6, 10, 11, 12, 24, 25, 26, 27, 31, 35, 36, 42, 43, 46)
COUNT = 3000
# Same order as trial() in board.py. Only plain tuples travel over USB.
Case = namedtuple("Case", "words start div execute shift pin init tx late drain feed")


def generate(cache):
    rows = [r for r in corpus.declarations() if int(r["id"]) in IDS]
    with patch.object(corpus, "declarations", return_value=rows):
        programs = corpus.assemble(cache)
    rng = Random(204012)
    result = []

    def group(i, count, variants):
        p = programs[i]
        _, words, start, _, execute, shift, pin, init, tx, _, inputs, *_ = corpus.case(i, p, 0)
        feed = (pin >> 15 & 31) if inputs else 0
        original = Case(words, start, 0, execute, shift, pin, init, tx, 0, 0, feed)
        unique = {}
        for label, edits in variants:
            c = tuple(original._replace(**edits))
            if c != original:
                unique[c] = f"{i}/{p.name} {label}"
        for c in rng.sample(list(unique), count):
            result.append((unique[c], c))

    def stepped(i):
        _, words, _, _, ex, sh, pin, *_ = corpus.case(i, programs[i], 0)
        spi = 24 <= i <= 27
        directions = [True] if i == 6 else [False, True] if spi else [False]
        for n in range(1, 33):
            for incoming in directions:
                bit = 20 if incoming else 25
                if n == (sh >> bit & 31 or 32):
                    continue
                s = (sh & ~(31 << bit)) | (n % 32 << bit)
                tag = ("push" if incoming else "pull") + "=" + str(n)
                yield tag, {"shift": s}
                yield tag+" reverse", {"shift": s ^ (1 << (18 if incoming else 19))}
                if not spi:
                    join = 0 if sh >> 30 else 1
                    yield tag+" join="+"-T"[join], {"shift": s & 0x3fffffff | join << 30}
                if i in (5, 11):
                    yield tag+" autopush=2", {"shift": s | 0x210000}
                if i == 5:
                    yield tag+" autopull", {"shift": s | 0x20000}
                if i != 6:
                    yield tag+" TX@"+str(n % 13+2), {"shift": s, "late": n % 13+2}
                    delayed = (words[0] & ~0x700 | 0x300,) + words[1:]
                    yield tag+" first-delay=3", {"shift": s, "words": delayed}
                if i in (4, 31, 35, 42, 43, 46):
                    yield tag+" side-dirs", {"shift": s, "execute": ex | 1 << 29}
                    yield tag+" side-opt", {"shift": s, "execute": ex | 1 << 30, "pin": pin + (1 << 29)}
                if i in (24, 25):
                    yield tag+" wrap=0", {"shift": s, "execute": ex & ~(31 << 12)}
                if spi and incoming:
                    yield tag+" PUSH-IFFULL", {"shift": s, "words": words[:-1]+(0x8060,)}
        if spi or i == 6:
            for n in (1, 2, 3):
                for t in range(10, 28):
                    yield f"push={n} RX@{t}", {"shift": sh & ~(31 << 20) | n << 20, "drain": t}

    def commands():
        _, words, _, _, ex, _, _, _, tx, *_ = corpus.case(12, programs[12], 0)
        assert words[16] == 0x60f0
        # One command record asks for two EXEC words. End the frame there.
        # A nested OUT consumes the second child itself, then stalls safely.
        for op, name in ((0xc020, "IRQ-WAIT"), (0x60f0, "OUT-EXEC"),
                         (0xa005, "MOV-pins-STATUS"), (0x8060, "PUSH-IFFULL"),
                         (0x80e0, "PULL-IFEMPTY"), (0xa042, "NOP")):
            for delay in range(8):
                frame = (tx[0], (op | delay << 8) << 16, tx[2])
                label = f"child={name}[{delay}]"
                for d in range(1, 8):
                    delayed = words[:16] + (words[16] | d << 8, words[17])
                    yield f"{label} EXEC-delay={d}", {"tx": frame, "words": delayed}
                for t in range(6, 18):
                    yield f"{label} TX@{t}", {"tx": frame, "late": t}
                if op == 0xa005:
                    for status in (1, 2, 3, 17):
                        yield f"{label} STATUS={status}", {"tx": frame, "execute": ex | status}

    for i in (4, 31, 35, 36, 46):
        group(i, 120, ((f"divider={d}/256", {"div": d}) for d in range(257, 768) if d != 512))
    group(12, 600, commands())
    for i in IDS:
        if i != 12:
            group(i, 120, stepped(i))
    assert len(result) == len(set(result)) == COUNT
    return result
