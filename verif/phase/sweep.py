"""Group phases only when every input sample and peer sample is identical."""
import argparse
import csv
import ctypes
from collections import defaultdict
from pathlib import Path

from mimic import regs
from mimic.host import Host
from traffic import Packet
from registered import Registered


PROFILES = (("can", 0), ("can", 2000), ("eth40", 0), ("eth48", 0),
            ("ls", 0), ("fs", 0), ("ls", 2500), ("fs", 500))


class Bus:
    def __init__(self, rtl, idle):
        self.rtl, self.level = rtl, idle
        self.n = 0
        rtl.start_chip()
        rtl.cycle.restype = ctypes.c_uint32
        assert self.read(regs.ID) == 0x4d494d43

    def tick(self, mid=None, addr=-1, write=False, data=0):
        self.n += 1
        return self.rtl.cycle(self.level if mid is None else mid, self.level, addr, write, data)

    def write(self, addr, data):
        self.tick(addr=addr, write=True, data=data)
        if regs.is_sequenced(addr):
            self.idle(2)

    def read(self, addr):
        return self.tick(addr=addr)

    def idle(self, count=1):
        for _ in range(count):
            self.tick()


def thresholds(folder):
    """Last tested offset at which the new level wins, in thirds of ps."""
    values = defaultdict(list)
    with (folder/"capture.csv").open() as f:
        for row in csv.DictReader(f):
            pin = int(row["pin"]) * (1 if row["edge"] == "rise" else -1)
            early = int(row["q_ps"]) < 12500
            values[pin, int(row["level"])].append((int(row["offset_ps"]), early))
    cuts = {}
    for key, sweep in values.items():
        last = max(t for t, early in sweep if early)
        assert [t for t, _ in sweep] == list(range(-4000, 4001, 10))
        assert last < 4000 and all(early == (t <= last) for t, early in sweep)
        cuts[key] = 3*last
    assert set(cuts) == {(k, v) for k in (2, 3, 5, 6, -6) for v in (0, 1)}
    return cuts


def events(p, cuts, skew):
    # Relative launch times minus the measured capture thresholds.
    # Pin -6 uses the falling edge *before* the replay cycle's rising edge.
    transitions = []
    error = []
    if p.kind == "can":
        error = [(p.slot+i)*p.bit - cuts[5, j] for j, i in enumerate((1, 7))]
    for t, pin, value in p.events:
        if p.usb and pin == p.dm:
            t += 3*skew
        transitions.append((t - cuts[pin, value], pin, value))
        if pin == 6 and p.kind.startswith("eth"):
            transitions.append((t + p.period//2 - cuts[-6, value], -6, value))
    return transitions, error


def ceildiv(a, b):
    return -(-a // b)


def intervals(p, wave, attempts=3):
    """Signed 10 ps phase grid. Split where even one sampled bit can change."""
    low, end = -(p.period//60), ceildiv(p.period, 60)
    bounds = {low, end}
    transitions, error = wave
    times = [t for t, _, _ in transitions] + error
    if p.kind == "can":
        # Include delimiter, ACK slot and next bit at 75%. The peer
        # observes the output *after* a coincident clock (floor vs ceil).
        times.extend(p.sample + k*p.bit + 1 for k in (-1, 0, 1))
    for attempt in range(attempts if p.retry else 1):
        for t in times:
            last = (-t - attempt*p.retry) % p.period
            if last*2 >= p.period:
                last -= p.period
            cut = last//30 + 1
            if low < cut < end:
                bounds.add(cut)
    ordered = sorted(bounds)
    for a, b in zip(ordered, ordered[1:]):
        yield a*10, (b-1)*10


def samples(p, wave, phase, attempts=3):
    transitions, error = wave
    result = []
    for attempt in range(attempts if p.retry else 1):
        start = phase*3 + attempt*p.retry
        changes = tuple((ceildiv(start+t, p.period), pin, v) for t, pin, v in transitions)
        if p.kind == "can":
            checks = tuple((start+p.sample+k*p.bit)//p.period for k in (-1, 0, 1))
            flag = tuple(ceildiv(start+t, p.period) for t in error)
        else:
            checks, flag = (), ()
        result.append((changes, checks, flag))
    return tuple(result)


def drive(bus, p, changes, current, stop):
    by_clock = defaultdict(list)
    for at, pin, level in changes:
        assert current <= at < stop
        by_clock[at].append((pin, level))
    mid = bus.level
    result = []
    for k in range(current, stop):
        for pin, value in by_clock.get(k, ()):
            if pin < 0:
                mid = value << 6
            else:
                bus.level = (bus.level & ~(1 << pin)) | value << pin
        # Echo what the chip drove on the previous clock.
        out = bus.rtl.drives()
        external = bus.level
        if p.usb:
            mask = (out >> 8) & (3 << p.base)
            bus.level = (external & ~mask) | (out & mask)
        elif p.kind == "can" and out & 0x1000:
            assert not out & 16
            bus.level &= ~0x30
        bus.tick(mid)
        bus.level = external
        result.append(bus.rtl.drives())
    return result


def trial(rtl, p, key, mode="stock"):
    bus = Bus(rtl, p.idle)
    host = Registered(bus, p.base, p.kind == "fs") if mode == "registered" else Host(bus)
    dev = p.setup(host)
    bus.idle(400)
    current = -2
    history = []
    for i, (changes, checks, flag) in enumerate(key):
        if p.usb:
            stop = changes[-1][0] + 32*p.cpb
        elif checks:
            stop = checks[1] + 1
        else:
            stop = max(t for t, _, _ in changes) + 160
        out = drive(bus, p, changes, current, stop)
        if checks:
            ack = [bool(out[t-current] & 0x1000) for t in checks[:2]]
            if ack[1]:
                # No error flag after a dominant ACK. Check both delimiters.
                following = drive(bus, p, [], stop, checks[2]+1)
                if ack[0] or following[-1] & 0x1000:
                    return ''.join(history) + 'B'
                bus.idle(250)
                return ''.join(history) + ('P' if p.delivered(dev) else 'D')
            history.append("B" if ack[0] else "M")
            if i < 2:
                # A failed transmitter sends six dominant bits. Drain the
                # receiver FIFO between attempts without restarting it.
                assert flag[0] >= stop
                drive(bus, p, [(flag[0], 5, 0), (flag[1], 5, 1)], stop, flag[1]+10)
                current = flag[1]+10
                before = bus.n
                dev.poll()
                current += bus.n - before
        elif p.usb:
            if p.handshake(out):
                return ''.join(history) + ('P' if p.delivered(dev) else 'D')
            history.append('B' if any(v >> 8 for v in out) else 'M')
            current = stop
        else:
            return 'P' if p.delivered(dev) else 'M'
    return ''.join(history)


def representatives(p, cuts):
    """One point per nominal capture sequence. Prefer wide phase intervals."""
    assert not p.ppm
    found = {}
    for skew in (range(-100, 101, 10) if p.usb else (0,)):
        wave = events(p, cuts, skew)
        for lo, hi in intervals(p, wave):
            phase = (lo + hi)//20 * 10
            key = samples(p, wave, phase)[0]
            score = (abs(skew) < 100, hi-lo, -abs(skew))
            if key not in found or found[key][0] < score:
                found[key] = (score, phase, skew)
    return [(phase, skew) for _, phase, skew in found.values()]


def drift_points(path, corner, kind, mode):
    """Exercise each observed drift verdict near the centre of a wide band."""
    found = {}
    with path.open() as f:
        for r in csv.DictReader(f):
            if (r["corner"], r["kind"], r["mode"]) != (corner, kind, mode):
                continue
            ppm, skew = int(r["ppm"]), int(r["skew_ps"])
            if not ppm or abs(skew) == 100:
                continue
            lo, hi = int(r["lo_ps"]), int(r["hi_ps"])
            key = ppm, r["result"]
            score = hi-lo, -abs(skew)
            if key not in found or score > found[key][0]:
                found[key] = score, (lo + hi)//20 * 10, skew
    assert found
    return [(ppm, ph, skew) for (ppm, _), (_, ph, skew) in found.items()]


def compare(rtl, p, cuts, mode, cache):
    for skew in (range(-100, 101, 10) if p.usb else [0]):
        wave = events(p, cuts, skew)
        last, start = None, None
        for lo, hi in intervals(p, wave):
            key = samples(p, wave, lo)
            assert key == samples(p, wave, hi)
            if key not in cache:
                cache[key] = trial(rtl, p, key, mode)
            result = cache[key]
            if last != result:
                if last is not None:
                    yield skew, start, lo-10, last
                last, start = result, lo
        yield skew, start, hi, last


def sweep(root, layout):
    rtl = ctypes.CDLL(str(root/layout/"chip.so"))
    limits = {corner: thresholds(root/(layout+"-"+corner)) for corner in ("slow", "fast")}
    with (root/(layout+".csv")).open("w") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow("layout corner kind ppm mode skew_ps lo_ps hi_ps result".split())
        for kind, ppm in PROFILES:
            if kind == "eth48" and layout != "A":
                continue
            packet = Packet(kind, ppm)
            for mode in (["stock", "registered"] if packet.usb else ["stock"]):
                cache = {}
                for corner, cuts in limits.items():
                    counts = defaultdict(int)
                    for skew, lo, hi, result in compare(rtl, packet, cuts, mode, cache):
                        writer.writerow([layout, corner, kind, ppm, mode, skew, lo, hi, result])
                        counts[result] += (hi-lo)//10 + 1
                    print(layout, kind, ppm, mode, corner, dict(counts), len(cache), flush=True)
                    out.flush()


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("root", type=Path)
    cli.add_argument("layout", choices=("main", "A"))
    args = cli.parse_args()
    sweep(args.root.resolve(), args.layout)
