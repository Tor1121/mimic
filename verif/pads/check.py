"""Pad safety over Sim recordings. Indices are one-based, including setup."""
from dataclasses import dataclass


# Expected I2C setup findings in the two replays. Keep these clocks in
# Result.high so an extra, missing or shifted drive remains visible.
I2C_TIMING_SETUP = dict.fromkeys(range(95, 100), (1 << 2) | (1 << 3))
I2C_TARGET_SETUP = dict.fromkeys(range(344, 349), (1 << 4) | (1 << 5))


def ranges(indices):
    """Inclusive runs, sorted in simulation order."""
    result = []
    for i in indices:
        if result and result[-1][1] + 1 == i:
            result[-1][1] = i
        else:
            result.append([i, i])
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in result)


@dataclass
class Result:
    clocks: int
    high: dict
    together: dict

    def details(self):
        for kind, events in (("high", self.high), ("together", self.together)):
            pins = sorted({p for mask in events.values() for p in range(16) if mask >> p & 1})
            for p in pins:
                yield kind, p, ranges(k for k, mask in events.items() if mask >> p & 1)


def check(out, oe, pins):
    """Sim._trace records pads_out and pads_oe *after* each ModelBus step.
    Upper outputs are dedicated, so their physical enable is constant.
    Keep a mask per offending clock to avoid double counting simultaneous pads.
    """
    if not out or len(out) != len(oe) or not pins or not set(pins) <= set(range(16)):
        raise ValueError("expected matching nonempty traces and physical pad numbers")
    mask = sum(1 << p for p in set(pins))
    result = Result(len(out), {}, {})
    old_data, old_enable = 0, 0xff00  # reset
    for k, (data, directions) in enumerate(zip(out, oe), 1):
        enable = directions | 0xff00
        high = mask & data & enable
        both = mask & (data ^ old_data) & (enable ^ old_enable)
        if high:
            result.high[k] = high
        if both:
            result.together[k] = both
        old_data, old_enable = data, enable
    return result
