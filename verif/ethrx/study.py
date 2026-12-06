"""Can the chip read 10BASE-T Ethernet, and with how many samples a bit?

A prototype of the receiver as hardware would do it, against a line modelled
to a fraction of a nanosecond: a frame with preamble and CRC, every edge
moved at random (jitter), rising edges late and falling ones early (the
distortion a slicer with an off-centre threshold makes), the sender's clock
off. Run it:

    python3 verif/ethrx/study.py [frames per point]

The decoder. A counter q of samples within the bit. Edges seen at the inner
values of q are where mid-bit edges should be. At the outer values they are
still taken as mid-bit edges, and q is moved one sample towards them. Edges
anywhere else are the edges between bits. A bit with no mid-bit edge is the
end of the frame. Six samples a bit: inner {0}, outer {5, 1}. Eight: inner
{0, 1}, outer {7, 2}. docs/eth-rx-notes.md has what came of it.
"""
import random
import sys
import zlib


def line(frame_bytes, rng, tb=100.0, jitter=0.0, dcd=0.0, lead=300.0):
    """Edges of a frame on the line: [(time ns, level after)], starting low.
    jitter: each edge moved by up to +-jitter ns. dcd: rising edges late and
    falling edges early by dcd/2 (the slicer's threshold is off centre)."""
    bits = []
    for byte in bytes([0x55] * 7 + [0xD5]) + frame_bytes + zlib.crc32(frame_bytes).to_bytes(4, "little"):
        bits += [(byte >> k) & 1 for k in range(8)]
    edges, level, t = [], 0, lead

    def to(new, when):
        nonlocal level
        if new != level:
            when += rng.uniform(-jitter, jitter) + (dcd / 2 if new else -dcd / 2)
            edges.append((when, new))
            level = new
    for b in bits:
        to(1 - b, t)                 # first half: the opposite of the bit
        to(b, t + tb / 2)            # second half: the bit
        t += tb
    to(1, t)                         # start of idle: high for three bit times ...
    to(0, t + 3 * tb)                # ... then nothing (a slicer reads low)
    return edges, bits[64:]


def sample(edges, rng, ts):
    t = rng.uniform(0, ts)
    until = edges[-1][0] + 2000
    out, level, i = [], 0, 0
    while t < until:
        while i < len(edges) and edges[i][0] <= t:
            level = edges[i][1]
            i += 1
        out.append(level)
        t += ts
    return out


ZONES = {6: ((0,), 5, 1, 2), 8: ((0, 1), 7, 2, 3)}       # inner, outer early, outer late, where the window is over


class Rx:
    def __init__(self, n=8, k=1, min_alt=6):
        self.N, self.K, self.min_alt = n, k, min_alt
        self.inner, self.oe, self.ol, self.end = ZONES[n]
        self.prev, self.state, self.q = 0, "idle", 0
        self.bits, self.frames = [], []

    def lost(self):
        if self.state == "data":
            self.frames.append(self.bits)
        self.state, self.bits = "idle", []

    def clock(self, x):
        edge, self.prev = x != self.prev, x
        if self.state == "idle":
            if edge:
                self.state, self.q, self.seen = "pre", 1, True       # this edge was at q = 0
                self.alt, self.last, self.lead = 0, x, 0
            return
        q, step = self.q, 1
        if q == self.end:
            if not self.seen:
                return self.lost()
            self.seen = False
        elif edge and not self.seen and (q in self.inner or q in (self.oe, self.ol)):
            self.seen = True
            if q == self.ol:
                self.lead = max(self.lead, 0) + 1
            elif q == self.oe:
                self.lead = min(self.lead, 0) - 1
            else:
                self.lead = 0
            if self.lead >= self.K:
                step, self.lead = 0, 0
            elif self.lead <= -self.K:
                step, self.lead = 2, 0
            if self.state == "pre":
                if x != self.last:
                    self.alt += 1
                elif x == 1 and self.alt >= self.min_alt:
                    self.state = "data"
                else:
                    self.state, self.bits = "idle", []
                    return
                self.last = x
            else:
                self.bits.append(x)
        self.q = (q + step) % self.N


def trial(n_bytes, rng, n=8, k=1, **how):
    frame = bytes(rng.randrange(256) for _ in range(n_bytes))
    edges, want = line(frame, rng, **how)
    rx = Rx(n, k)
    for x in sample(edges, rng, 100.0 / n):
        rx.clock(x)
    return rx.frames == [want]


def rate(n_bytes, runs, seed=1, **how):
    rng = random.Random(seed)
    return sum(trial(n_bytes, rng, **how) for _ in range(runs)) / runs


if __name__ == "__main__":
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    for n, k in ((6, 1), (6, 2), (8, 1), (8, 2)):
        print("%d samples a bit, k=%d; frames of 102 bytes, %d each; fraction read right" % (n, k, runs))
        for jitter in (0, 4, 8, 10, 12, 14, 16, 20):
            row = ["%5.2f" % rate(102, runs, n=n, k=k, jitter=jitter, dcd=d) for d in (0, 4, 8, 12, 16)]
            print("   jitter +-%2d ns: distortion 0/4/8/12/16 ns: %s" % (jitter, " ".join(row)))
        print("   the sender's clock off (jitter +-4, distortion 4), 102 / 1518 bytes: " + "  ".join(
            "%+d ppm %.2f/%.2f" % (ppm, rate(102, runs, n=n, k=k, jitter=4, dcd=4, tb=100 * (1 + ppm * 1e-6)),
                                   rate(1518, max(20, runs // 10), n=n, k=k, jitter=4, dcd=4, tb=100 * (1 + ppm * 1e-6)))
            for ppm in (-1000, -200, 200, 1000)))
