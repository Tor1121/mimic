"""Static coverage of generated writers (excluding setup, halt and sampler)."""
from collections import Counter
import sys
import types
from unittest.mock import patch

import random_machines as first
import random_second as second
import random_third as third


def counts(source, suite):
    env = {"__name__": "offline"}
    with patch.dict(sys.modules, machine=types.SimpleNamespace(mem32=None, freq=None)), \
            patch("time.sleep_us", None, create=True):
        exec(source, env)
    counts = Counter()
    fractions = set()
    for k in range(env["COUNT"]):
        pair = env["case"](k)
        for i, sm in enumerate(pair[:2]):
            div, shift, child, tx, words = sm[3:] if suite == 1 else sm[:5]
            assert len(words) <= (14 if suite == 1 else 13)
            assert 0 <= shift >> 30 < 3
            assert len(tx) <= (8 if shift >> 30 == 1 else 4)
            fractions.add(div & 255)
            counts["joined RX"] += shift >> 30 == 2
            counts["joined TX"] += shift >> 30 == 1
            counts["autopush"] += bool(shift & 0x10000)
            counts["autopull"] += bool(shift & 0x20000)
            counts["both automatic"] += shift & 0x30000 == 0x30000
            counts["left OUT"] += not shift & 0x80000 and any(w >> 13 == 3 for w in words)
            for w in words:
                op = w & 0xe0ff
                if suite != 2 and w & 0x1000 and w & 0x700:
                    counts["side + delay"] += 1
                    if op in (0xa081, 0x60f0):
                        counts["side + delay + EXEC"] += 1
                if op in (0xa081, 0x60f0):
                    counts["MOV EXEC" if op == 0xa081 else "OUT EXEC"] += 1
                    if child >> 13 == 1:
                        counts[("GPIO", "PIN", "IRQ")[(child >> 5) & 3] + " WAIT child"] += 1
                if op == 0xa045:
                    counts["MOV Y,STATUS"] += 1
                if op >> 5 == 0x60a0 >> 5:
                    counts["OUT PC"] += 1
                if op >> 5 == 6:
                    counts["JMP PIN"] += 1
                if op >> 5 == 4:
                    counts["JMP Y--"] += 1
                if op >> 5 == 0xc020 >> 5:
                    counts["IRQ WAIT"] += 1
    counts["distinct fractions"] = len(fractions)
    return counts


def main():
    results = [counts(source, i) for i, source in enumerate(
        (first.SCRIPT.read_text(), second.script(), third.script()), 1)]
    for key in sorted(set().union(*results)):
        print(f"{key:24}", *(r[key] for r in results))


def audit():
    """Compare sampled bits to live output latches and count actual stalls."""
    from third_check import Bus, Mimic, IDS

    bus = Bus(3, None, Mimic)
    fake = types.SimpleNamespace(mem32=bus, freq=lambda: 125000000)
    env = {"__name__": "offline"}
    stats = Counter()
    want = third.expected()

    def trace(us):
        history = []
        blocked = False
        for _ in range(270):
            bus.tick()
            history.append(bus.chip.pads_out >> 2 & 3)
            blocked |= bus.chip.sm[0].child_blocked
        stats["blocked children"] += blocked
        stats["RX full at IN"] += bus.chip.sm[0].pc == 12 and len(bus.chip.fifo[0].rx) == 8
        stats["TX empty at OUT"] += bus.chip.sm[0].pc == 13 and not bus.chip.fifo[0].tx
        if k >= 0:
            for i, (x, y) in enumerate(zip([0] + history, history)):
                edges = bin(x ^ y).count("1")
                stats["edges"] += edges
                stats["visible"] += edges * (i+4 < 128)
        assert first.samples(want[k]) == ([0]*4 + history)[:128]

    with patch.dict(sys.modules, machine=fake), patch("time.sleep_us", trace, create=True):
        exec(third.script(), env)
    for k in IDS:
        assert env["one"](env["case"](k)) == want[k], k
    print(dict(stats))


if __name__ == "__main__":
    main()
    if "--audit" in sys.argv:
        audit()
