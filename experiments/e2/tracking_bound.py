# SPDX-License-Identifier: Apache-2.0
"""Local integer timing argument for the tracking program's USB data loop.

Assume a clean, constant-rate NRZI sender, correct bit stuffing and two
synchronous input stages. Eliminate the continuous initial phase before
enumerating short runs. All times are integer chip clocks at SM inputs.
This checks the schedule, independently of the RTL implementation checks.
"""
from fractions import Fraction
import json

from later import need


def boundaries(n):
    # Sample(j) = ceil(phase + period*j). Subtract Sample(0) and 4*j.
    # The remainder is monotone and its absolute value is at most one.
    # Include every possible jump location, even if unreachable.
    assert Fraction(4, 399)*n < 1
    yield [4*i for i in range(n+1)]
    for direction in (-1, 1):
        for at in range(1, n+1):
            yield [4*i + direction*(i>=at) for i in range(n+1)]


def bound():
    period = (Fraction(4000000, 1002500), Fraction(4000000, 997500))
    worst = max(abs(p-4) for p in period)
    assert worst == Fraction(4, 399)
    # 16 SYNC+PID and 32 payload bits. No more than eight inserts
    # before handoff. The first in the tracking loop is one tick later.
    prefix, links = 0, 0
    for n in range(48, 57):
        for s in boundaries(n+1):
            for i in range(n+1):
                tick = 4*i+1+(i == n)
                assert s[i] <= tick < s[i+1]
            for back in range(7):
                pulse = s[n-back] + 2 + 4*back
                # Clear the stale IRQ immediately before the handoff IN.
                # A simultaneous new IRQ wins in the core.
                assert tick-1 <= pulse and tick <= pulse+1
                prefix += 1

    # Last D- transition at symbol 0. Six ones force a transition,
    # so the gap to the next transition is at most seven symbols.
    # For each possible last strobe P, I is the IN it services.
    # Induction hypothesis I <= P+1. WAIT consumes IRQ6 on the
    # following clock or when it becomes visible, whichever is later.
    gaps, enters = set(), set()
    for i in range(1, 8):
        for s in boundaries(i+1):
            prev = 4*(i-1)+2
            assert prev < s[i] < prev+4
            # Ending here puts the last WAIT at prev+1, relative to
            # first synchronized SE0 at t=2 in tracking_timing.sv.
            enters.add(prev+1 - s[i]+2)
            for changed in (True, False):
                if i == 7 and not changed:
                    continue
                pulse = s[i]+2 if changed else prev+4
                assert 3 <= pulse-prev <= 5
                gaps.add(pulse-prev)
                assert pulse < s[i+1] < pulse+4
                # From an on-time IN the bound tightens to I' <= P'.
                # A late IN cannot persist for two successive steps.
                for extra in (0, 1):
                    wait = prev+1+extra
                    take = wait+2
                    assert wait < pulse
                    assert s[i] <= take < s[i+1]
                    assert take <= pulse+extra
                    for next_pulse in (pulse+4, s[i+1]+2):
                        assert next_pulse-prev >= 7
                        assert max(take, pulse)+3 <= next_pulse
                        links += 1
    assert enters == {0, 1, 2} and gaps == {3, 4, 5}
    return dict(ppm=[-2500, 2500], prefix_cases=prefix, loop_cases=links,
                strobe_spacing=sorted(gaps), final_wait=sorted(enters),
                assumptions=["constant sender rate", "correct NRZI stuffing",
                             "uniform sampling", "two input flops", "no contention"])


if __name__ == "__main__":
    need(__debug__, "Assertions required")
    print(json.dumps(bound(), indent=2))
