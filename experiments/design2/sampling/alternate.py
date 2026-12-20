"""Include different rising and falling sampling times in the 48 MHz proof."""
from collections import deque

from edge_bounds import DRIFT, HALF, SAMPLE, include, sample_edge
from mimic.model import MRX_IDLE, MRX_PRE, MRX_DATA, mrx_sample


class Mismatch(Exception):
    """A possible sample sequence could not be certified."""


# Use 96,000 integer units per ns so each whole picosecond is exact.
STEP = SAMPLE * 5
MINIMUM = (HALF - DRIFT) * 5
MAXIMUM = (HALF + DRIFT) * 5


def confirm(check):
    if not check:
        raise Mismatch


def close(rise, fall, jitter_ps):
    # Earliest setup and latest hold threshold at each sample. Absorb
    # the independent displacement of each line transition in both ends.
    opening = [(a - jitter_ps) * 96 for a, _ in (rise, fall)]
    closing = [(b + jitter_ps) * 96 for _, b in (rise, fall)]
    if not (0 <= jitter_ps <= 8000 and all(a <= b for a, b in (rise, fall))):
        raise ValueError("Invalid timing range")
    # At least one sample must separate even the closest transitions.
    confirm(MINIMUM > STEP + max(closing) - min(opening))

    def possibilities(key, interval, halves):
        previous, clock = key
        a, b = interval
        low, high = a + halves * MINIMUM, b + halves * MAXIMUM
        # Time of the next ideal transition relative to the previous
        # observed transition. Search for the first NEW sample.
        for phase in (0, 1):
            left = opening[1 - phase] - STEP
            right = closing[phase]
            start = -((right - low) // STEP)
            stop = (high - left) // STEP
            if (start + clock) % 2 != phase:
                start += 1
            for k in range(start, stop + 1, 2):
                if k <= 0:
                    raise ValueError("Sample order ambiguous")
                future, events = sample_edge(previous, k)
                bounds = max(left, low - k * STEP), min(right, high - k * STEP)
                assert bounds[0] <= bounds[1]
                yield (future, phase), bounds, tuple(events), k

    def extra(key, bounds):
        answer = {}
        for nxt, span, events, _ in possibilities(key, bounds, 1):
            confirm(not events)
            include(answer, nxt, span)
        assert answer
        return answer

    def decode(states, bit, want):
        result = {}
        for key, interval in states.items():
            same = key[0][0] == bit
            before = extra(key, interval) if same else {key: interval}
            for last, bounds in before.items():
                for nxt, span, events, k in possibilities(last, bounds, 1 if same else 2):
                    confirm(events == (() if want is None else ((k, want),)))
                    confirm(nxt[0][0] == bit and nxt[0][5] == bit and nxt[0][3] == 1)
                    confirm(nxt[0][1] == (MRX_PRE if want is None else MRX_DATA))
                    include(result, nxt, span)
        assert result
        return result

    # Cover every sender phase, both choices of first clock edge and the
    # alternating preamble including the final repeated one.
    quiet = (0, MRX_IDLE, 0, 0, 0, 0)
    first, signal, _ = mrx_sample(quiet, 1, 2)
    confirm(signal is None and first[1] == MRX_PRE)
    states = {(first, phase): (opening[1 - phase] - STEP, closing[phase]) for phase in (0, 1)}
    for position in range(1, 64):
        bit = 1 if position == 63 else 1 - position % 2
        states = decode(states, bit, "start" if position == 63 else None)
    # Arbitrary payload length and arbitrary next bit. Merge intervals
    # outwards when two paths reach the same decoder and clock state.
    work = deque(states)
    while work:
        key = work.popleft()
        for bit in (0, 1):
            for nxt, bounds in decode({key: states[key]}, bit, ("bit", bit)).items():
                if include(states, nxt, bounds):
                    work.append(nxt)
    for bit in (0, 1):
        for key, (a, b) in decode(states, bit, ("bit", bit)).items():
            low, high = states[key]
            assert low <= a <= b <= high
    # Check end of frame from every possible final bit, followed by
    # at least twenty low samples and the start of the next preamble.
    for key, interval in states.items():
        level = key[0][0]
        final = {key: interval} if level else extra(key, interval)
        for last, bounds in final.items():
            seen = False
            for (state, _), _, events, _ in possibilities(last, bounds, 7 if level else 6):
                seen = True
                confirm(tuple(event for _, event in events) == ("end",))
                for _ in range(20):
                    state, signal, _ = mrx_sample(state, 0, 2)
                    confirm(signal is None)
                confirm(state[0] == 0 and state[1] == MRX_IDLE)
                confirm(mrx_sample(state, 0, 2) == (state, None, None))
                confirm(mrx_sample(state, 1, 2) == mrx_sample(quiet, 1, 2))
            assert seen
    return len(states)


def sweep(rise, fall, initial):
    """Largest whole 10 ps step certified, never an analog failure threshold."""
    low, high = initial // 10, 800
    close(rise, fall, 10 * low)
    while low + 1 < high:
        middle = (low + high) // 2
        try:
            close(rise, fall, 10 * middle)
        except Mismatch:
            high = middle
        else:
            low = middle
    try:
        close(rise, fall, 10 * high)
    except Mismatch:
        return low * 10, close(rise, fall, 10 * low)
    raise ValueError("No upper limit in search range")


if __name__ == "__main__":
    import json
    from pathlib import Path
    import sys

    from aperture import observe
    from edge_bounds import compare_rtl, prove

    if not __debug__:
        raise SystemExit("Use Python with assertions enabled")
    assert compare_rtl() == 18432 and prove() == 42
    assert sweep((0, 0), (0, 0), 7270) == (7270, 84)
    data = observe(Path(sys.argv[1]))
    for item in data:
        item["states"] = close(item["rise"], item["fall"], item["remaining_ps"])
    print(json.dumps(data, indent=2))
