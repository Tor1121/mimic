# SPDX-License-Identifier: Apache-2.0
"""Bound symbol sampling with independent bounded perturbations of USB edges."""
from fractions import Fraction
from itertools import product
import json

from later import need


def errors(count):
    # From a reference boundary, integer residuals after sampling fit in
    # {0,1} or {-1,0}. They need not be monotone. Project onto just the
    # relevant boundaries, including every possible correlation.
    return sorted(set(product((0, 1), repeat=count)) | set(product((-1, 0), repeat=count)))


def bound():
    peak = Fraction(6, 32)
    drift = max(abs(Fraction(4000000, 1000000 + r)-4) for r in (-2500, 2500))
    # For any pair of boundaries up to 57 symbols apart, the difference
    # from their nominal separation is <1 chip clock before sampling.
    # Rounding up both boundaries can then change the separation by at
    # most one clock. This also applies to a run ending at SE0.
    span = 57*drift + 2*peak
    assert span == Fraction(53, 56) and span < 1
    prefix = 0
    for n in range(48, 57):  # through SYNC, PID, first 32 bits and inserts
        for i in range(n+1):
            for here, after in errors(2):
                tick = 4*i+1+(i == n)
                assert 4*i+here <= tick < 4*(i+1)+after
                prefix += 1
        for edge in (-1, 0, 1):
            # Whatever the position of the last transition, each symbol
            # without a transition adds four cycles to its centered strobe.
            p = 4*n+2+edge
            handoff = 4*n+2
            assert handoff-1 <= p and handoff <= p+1

    gaps, arrival, checks = set(), set(), 0
    # Symbol zero is the latest level transition. Each stuffed zero
    # causes an edge. Even a discarded stuff bit takes one loop turn.
    for i in range(1, 8):
        prev = 4*(i-1)+2
        for here, after in errors(2):
            start, end = 4*i+here, 4*(i+1)+after
            assert prev < start < prev+4
            arrival.add(prev+1-start+2)
            for edge in ((True,) if i == 7 else (False, True)):
                p = start+2 if edge else prev+4
                gaps.add(p-prev)
                assert p < end < p+4
                for lag in (0, 1):
                    # Previous IN can be a clock late at handoff.
                    prev_in = prev+lag
                    wait = prev_in+1
                    take = max(prev_in, prev)+3
                    assert wait < p and start <= take < end and take <= p+lag
                    for next_p in (p+4, end+2):
                        # Recover from any handoff lag within two turns.
                        assert max(take, p)+3 <= next_p
                        checks += 1
    widths = [8+x for x in (-1, 0, 1)]
    assert arrival == {0, 1, 2} and gaps == {3, 4, 5}
    return dict(peak_clocks=str(peak), max_ppm=2500, worst_span_clocks=str(span),
                scope="synchronized DATA sampling schedule after correct token and entry",
                prefix_checks=prefix, loop_checks=checks, relative_strobe=sorted(arrival),
                strobe_intervals=sorted(gaps), se0_width=widths)


if __name__ == "__main__":
    need(__debug__, "Assertions required")
    print(json.dumps(bound(), indent=2))
