"""Move each falling-edge interval by the change in high time."""
from fractions import Fraction
import math

if __package__:
    from .aperture import budget
else:
    from aperture import budget


def sample(rise, fall, percent):
    """Shift by a fraction of the exact 48 MHz period. Round out to whole ps."""
    if percent not in (45, 50, 55):
        raise ValueError("Unmeasured duty cycle")
    delta = Fraction(125000, 6) * (percent - 50) / 100
    a, b = rise
    c, d = fall
    if a > b or c > d:
        raise ValueError("Backwards timing interval")
    return (a, b), (c + math.floor(delta), d + math.ceil(delta))


def enclose(measurements):
    """One bound for a set of reports at one corner of a single placement."""
    if not measurements:
        raise ValueError("No timing reports")
    intervals = [sample(*m) for m in measurements]
    rise, fall = [(min(x for x, _ in times), max(y for _, y in times))
                  for times in zip(*intervals)]
    return rise, fall, budget(rise, fall)


def prove(cases):
    """Double-check the bound by allowing the two clock edges to alternate."""
    from alternate import close
    rise, fall, limit = enclose(cases)
    return limit, close(rise, fall, limit)
