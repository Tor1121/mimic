"""Compute the entire response without executing any of the programs."""
from collections import Counter
from hashlib import sha256

if __package__:
    from .endpoints import SLOT, stimuli
else:
    from endpoints import SLOT, stimuli


def expected(program, phase, address, width, a, b, first):
    # Use explicit aliases so a mistake in the compiled mask is visible.
    if address in (42, 43, 46, 47):
        offset, high, value = 4, max(2, width), 4 | a
    elif address in (84, 85, 86, 87):
        if program == "two":
            offset, high, value = 4, max(2, width), 8 | b
        else:
            wait = (first - phase) % 3 if program == "poll" else 0
            if wait >= width:
                return [0] * SLOT
            offset, high, value = 6 + wait, 7, 8 | b
    else:
        return [0] * SLOT
    return [0] * offset + [value] * high + [0] * (SLOT - offset - high)


def check(want, got):
    if got != want:
        raise ValueError(f"Expected {want}, saw {got}")


def audit(program, lines):
    # Only the phase of the single polling machine depends on enable timing.
    # Allow one phase for the entire run. Never refit it between addresses.
    possible = set(range(3)) if program == "poll" else {0}
    counts = Counter()
    transcript = sha256()
    phase, seen = 0, 0
    events = iter(stimuli())
    for row in lines:
        if row.startswith(("ERROR", "FATAL")):
            raise ValueError(row)
        if not row.startswith("BUS "):
            continue
        r = next(events, False)
        if r is None:
            phase += 1
            r = next(events, False)
        if not r:
            raise ValueError("extra slot")
        _, start, select, sensor, encoded = row.split()
        if int(start) != 1 + SLOT * seen + phase:
            raise ValueError("lost a sampling edge")
        if int(select) != r.address or int(sensor) != 4*r.a + r.b or len(encoded) != SLOT:
            raise ValueError("wrong stimulus")
        trace = [int(c, 16) for c in encoded]
        possible = {k for k in possible if expected(program, phase, *r, k) == trace}
        if not possible:
            raise ValueError(f"No matching phase, slot {seen}, {r}, got {trace}")
        check(expected(program, phase, *r, min(possible)), trace)
        counts["requests"] += 1
        if any(trace):
            index = next(j for j, d in enumerate(trace) if d)
            counts[f"endpoint_{trace[index] >> 2}_edge_{index+1}"] += 1
        else:
            counts["no_reply"] += 1
        transcript.update((row.rstrip()+"\n").encode())
        seen += 1
    if seen != 24 * 6 * 128 or phase != 23 or len(possible) != 1 or next(events, False):
        raise ValueError("incomplete sweep")
    return dict(program=program, counts=dict(sorted(counts.items())),
                first_sample_phase=min(possible) if program == "poll" else None,
                waveform_sha256=transcript.hexdigest())
