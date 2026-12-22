# SPDX-License-Identifier: Apache-2.0
"""Check the valid token and ACK sample positions on the optional image."""
from collections import Counter
from fractions import Fraction
import json

from checked_udp import pages
from live48 import match_image, token_pairs
from mimic import isa, peers_usb as usb
from turnaround import ACK_TIMEOUT, GATE


def visits(code, pcs, mask=31):
    """Known path through one program, including the instruction delays."""
    clock = 0
    for pc in pcs:
        yield clock, pc
        clock += 1 + ((code[pc] >> 8) & mask)


def token_samples(target):
    code = match_image(target, prefetch=True)
    first = code.index(isa.encode_wait(1, isa.WAIT_PIN, 0))
    extra = len(target)-32
    # Two sets of 15 loop iterations and one final input each.
    head = list(range(first, 8)) + [8, 9]*15 + [10, 11, 12, 13]
    body = [14, 15, 16]*15 + [17, 18, 19, 20]
    tail = [21, 22]*(extra+2) + [23, 25, 26, 27, 28, 29]
    samples = []
    for t, pc in visits(code, head+body+tail):
        word = code[pc]
        if (word & ~0x1f00) == isa.encode_in(isa.SRC_PINS, 2):
            samples.append(t)
        if pc == 23:
            assert word == isa.encode_jmp(isa.JMP_PIN, 25)
            samples.append(t-1)  # PIN_MATCH_B sampled the pair one clock ago
    assert word == isa.encode_irq(False, False, 0)
    assert t == 4*(34+extra)+7
    return samples


def ack_samples():
    code = pages()[4].instructions
    path = [13, 14, 15, 1] + [16, 17]*15 + [18, 20, 22, 23, 24, 25]
    result = []
    for t, pc in visits(code, path):
        if pc in (14, 16, 25):
            result.append(t)
        if pc in (18, 20):
            assert code[pc] >> 5 & 7 == isa.JMP_PIN
            result.append(t-1)  # PIN_MATCH checks SE0
    return result


def eye(samples):
    """Minimum distance to a legal transition, in 48 MHz clock periods."""
    before, after = [], []
    slow = Fraction(4_000_000, 999500)
    fast = Fraction(4_000_000, 1000500)
    jitter = Fraction(2, 10)  # Opposite 0.1-clock offsets at K and an edge
    low, high = [Fraction(ns*48, 1000) for ns in (160, 175)]
    n = len(samples)-3
    for i, t in enumerate(samples):
        if i < n:
            left = i*slow + (jitter if i else 0)
            right = (i+1)*fast - jitter
        elif i < n+2:
            left = n*slow + jitter
            right = n*fast - jitter + low
        else:
            left = n*slow + jitter + high
            right = (n+2)*fast - jitter + low
        # Unknown first edge phase. The first observed K lags the
        # true transition by anywhere from zero up to one full tick.
        before.append(t-left)
        after.append(right-(t+1))
    assert min(before+after) > 0
    return dict(before=float(min(before)), after=float(min(after)))


def gate_delays():
    code = GATE.instructions
    # Start on the SET PINS that begins J. IRQ0 clear, then one
    # clock for WAIT 0, one for WAIT 1, less two to sample the pads.
    def release(path):
        (t, pc) = list(visits(code, path, 3))[-1]
        assert code[pc] == isa.encode_irq(True, False, 0)
        return t
    empty = release([25, 26, 27, 28, 8])
    quiet = [25, 26, 27, 5] + [6, 7]*32 + [8]
    probes = [t-2 for t, pc in visits(code, quiet, 3) if pc == 6]
    assert probes == list(range(7, 70, 2))
    hold = release([6, 29] + [30]*17 + [31, 8])
    back = [next(p for p in probes if p >= k)+2+hold-k for k in range(8, 70)]
    # SM1 sees IRQ2 three clocks before J unless a watchdog restart
    # adds up to three clocks. Four instructions precede the D- wait.
    last = [(-3+restart) + 4 + ACK_TIMEOUT - 1 - 2 for restart in range(4)]
    return dict(after_nak=empty, after_silence=release(quiet),
                after_ack_k=sorted(set(back)), last_ack_k=last)


def summary():
    counts, paths = Counter(), {}
    for n in range(2048):
        address, endpoint = divmod(n, 16)
        target = token_pairs(address, endpoint)
        independent = usb.symbols(usb.token("IN", address, endpoint))
        assert target == [m+2*p for m, p in independent[:-3]]
        extra = len(target)-32
        counts[extra] += 1
        if extra not in paths:
            samples = token_samples(target)
            assert len(samples) == len(independent)
            paths[extra] = eye(samples)
    return dict(counts=dict(counts), token=paths, ack=eye(ack_samples()),
                release=gate_delays())


if __name__ == "__main__":
    print(json.dumps(summary(), indent=2))
