# SPDX-License-Identifier: Apache-2.0
"""Longest possible sequence of low polls during a Manchester frame."""
import json

from decode import expect
from quad import chronological, physical
from replay import end

BITS = 72*8


def boundary(half):
    return (12*half+2)//5


def longest(start, every, skip=None):
    # At each bit boundary only the longest trailing low run can
    # increase the answer. Both choices for the new bit are possible
    # after every prefix. Bit values on distinct cells are independent.
    tail = worst = 0
    for i in range(BITS):
        times = range(start+boundary(2*i), start+boundary(2*i+2))
        taps = [t >= start+boundary(2*i+1) for t in times
                if t % every == 2 % every and t % 128 != skip]
        possibilities = []
        for first in (0,1):
            n = tail
            for second in taps:
                n = 0 if first ^ second else n+1
                worst = max(n, worst)
            possibilities.append(n)
        tail = max(possibilities)
    return worst


def quad_tail(bound):
    taps = [t for t in range(bound-12, bound+96) if t%4==2 and t%128!=122]
    high = [t for t in taps if t<bound]
    expect(len(high)>=2, "no final high")
    # Sixteen low polls. All are on the same phase as the end of
    # the record, which is the first excluded sample.
    return [t for t in taps if t>=bound][15]-bound


def analyze():
    addresses = [physical(i) for i in range(1024)]
    expect(sorted(addresses) == list(range(1024)), "ring alias")
    expect(all(chronological(a | 1024)==i for i,a in enumerate(addresses)), "bad inverse")
    expect(all((addresses[i] ^ addresses[(i+32)%1024]).bit_count()==1
               for i in range(1024)), "bank boundary")
    pulse = boundary(2*BITS+6)
    three = max(longest(p,2) for p in range(2))
    four = max(longest(p,4,122) for p in range(128))
    expect(max(three,four)<16, "could fire before frame end")
    # A slower polling proposal can see only the low half of every
    # bit for an entire frame. Keep this as a sensitivity control.
    five = longest(0,5)
    expect(five>=16, "missed slower polling failure")
    # The timeout is measured from the final observed high. Include
    # every possible phase and the longer closing slot at Y==0.
    a = [end(t-i+37)[0]-t for t in range(3*5120,4*5120) for i in (1,2)]
    b = [quad_tail(t) for t in range(128,256)]
    expect(min(a+b)>=0, "truncated burst")
    def profile(hold, low, tails):
        return dict(maximum_low_polls=low, samples_after_pulse=[min(tails),max(tails)],
                    history_before_preamble=hold-pulse-max(tails))
    return dict(independent_bits=BITS, clocks_through_pulse=pulse,
                three=profile(5120,three,a), four=profile(4096,four,b),
                slower_control=five)


if __name__ == "__main__":
    print(json.dumps(analyze(),indent=2))
