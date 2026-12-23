"""Score digital pad release from the timestamped pin transitions."""
from decimal import Decimal

from record import check

# The submission is checked for 48 MHz in record.py. Round down to the
# simulator grid so that a transition a fraction past one period fails.
LIMIT_PS = 10**12 // 48_000_000


def read_trace(path):
    events = []
    samples = []
    for line in path.read_text().splitlines():
        tag, stamp, reset, enables, outputs = line.split()
        stamp = Decimal(stamp)
        ps = int(stamp)
        check(ps == stamp and (not events or ps >= events[-1][0]),
              "invalid reset timestamp")
        check(reset == "0", "reset released during observation")
        check(len(enables) == len(outputs) == 8 and set(enables + outputs) <= {"0", "1"},
              "unknown pad state")
        if tag == "sample":
            samples.append(ps)
        else:
            check(tag == ("event" if events else "assert"), "missing reset edge")
        events.append((ps, int(enables, 2), int(outputs, 2)))
    check(samples == [1000, 100000] and events[-1][0] == 100000, "incomplete reset window")
    check(events[0][:2] == (0, 255) and events[0][2] & 16, "outputs were not driven at reset")
    return events


def release_times(events):
    times = [None] * 8
    previous = 255
    low = None
    for ps, enables, outputs in events:
        check((enables & ~previous) == 0, "output enable reasserted")
        for bit in range(8):
            if (previous ^ enables) & (1 << bit):
                times[bit] = ps
        previous = enables
        if outputs:
            low = None
        elif low is None:
            low = ps
    check(previous == 0 and low is not None, "incomplete release")
    return times, low


def within_period(times, low):
    return max(max(times), low) <= LIMIT_PS


def score(folder):
    events = read_trace(folder / "release.txt")
    times, low = release_times(events)
    # Keep bit 0 high for one picosecond beyond the last allowed tick.
    late = [(t, oe | 1, out) for t, oe, out in events if t <= LIMIT_PS]
    late.append((LIMIT_PS + 1, late[-1][1] & ~1, late[-1][2]))
    late.extend(event for event in events if event[0] > LIMIT_PS)
    ok = within_period(times, low)
    if ok:
        check(not within_period(*release_times(late)), "late release escaped")
    pins = ", ".join(f"{t/1000:.3f}" for t in times)
    _, oe, out = next(event for event in reversed(events) if event[0] <= 1000)
    return [ok, f"All disabled by {max(times)/1000:.3f} ns. OE bits 0–7 in ns [{pins}]. "
            f"Dedicated outputs low by {low/1000:.3f} ns. At 1 ns OE=0x{oe:02X}, OUT=0x{out:02X}."]
