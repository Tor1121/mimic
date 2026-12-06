#!/usr/bin/env python3
"""How bad a line, and how slow a driver, the USB device takes: the figures
in docs/architecture.md ("How much a real line may wobble", "A driver as
slow as a real one") come from here. Not part of the test suite (it takes
minutes); the suite has one case of each kind. Run from sw/:

    python3 tests/usb_margins.py line       # sweeps of the last bit, the jitter, the first bit
    python3 tests/usb_margins.py corners    # all three at the allowed limits, and a third beyond
    python3 tests/usb_margins.py time       # the driver looking every 1, 2.3 and 4.1 ms, at real time scales
    python3 tests/usb_margins.py answers    # when each kind of answer starts

Clocks are 42 ns (24 MHz, sixteen to a bit of 667 ns)."""
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import test_usb_device as T                      # noqa: E402
from mimic import peers_usb as usb_ls            # noqa: E402
from mimic import regs as R                      # noqa: E402
from mimic.drivers import usb_device             # noqa: E402

BIT = T.BIT


def enumerate_once(first=0.0, last=0.0, jitter=0.0, seed=0, every=64, **scales):
    """One enumeration; (transfers that came out right, of how many, answer times)."""
    log = []
    host = usb_ls.Host(usb_ls.enumerate_device(log, 0x2C, **scales), BIT * (1 + (-0.0025, 0.0025)[seed % 2]),
                       first_bit=first, last_bit=last, jitter=jitter, seed=seed, frame=1500 if scales else 0)
    bus = T.Bus(host, addr=0)
    ep0 = usb_device.Control(bus.dev, T.DESCRIPTORS)
    while not host.done and bus.i < 60_000_000:
        bus.b.run(every)
        ep0.poll()
    good = sum(1 for got, want in zip(log, T.ENUMERATION) if got == want)
    return good, len(T.ENUMERATION), (min(host.turnaround), max(host.turnaround)) if host.turnaround else (0, 0)


def sweep(name, values, seeds, **fixed):
    for v in values:
        runs = [enumerate_once(seed=s, **{name: v}, **fixed) for s in range(seeds)]
        whole = sum(1 for good, of, _ in runs if good == of)
        print("  %-8s %+5.2f clocks (%+4.0f ns): %d of %d enumerations complete; answers %.1f to %.1f bit times" % (
            name, v, v * 1000 / 24, whole, seeds, min(t[0] for _, _, t in runs), max(t[1] for _, _, t in runs)), flush=True)


def line():
    print("last bit before the end of packet, longer by (allowed: 7.2 clocks after a hub)")
    sweep("last", [0, 4, 7.2, 9, 10, 11, 12], 2)
    print("every edge moved at random by up to (allowed: 0.9, which is 1.8 between neighbours)")
    sweep("jitter", [0.9, 1.2, 1.5, 1.75, 2.0], 4)
    print("first bit wider or narrower by (allowed: 1.44 after a hub)")
    sweep("first", [-3, -2, -1.44, 1.44, 2, 3], 2)


def corners():
    for jitter in (0.9, 1.2):
        for last in (7.2, -0.96):
            for first in (1.44, -1.44):
                runs = [enumerate_once(first, last, jitter, seed) for seed in range(6)]
                print("  first %+.2f  last %+.2f  jitter %.1f: %d of 6 complete" % (
                    first, last, jitter, sum(1 for good, of, _ in runs if good == of)), flush=True)


def real_time():
    for ms in (1.0, 2.3, 4.1):
        t0 = time.time()
        good, of, (lo, hi) = enumerate_once(1.44, 7.2, 0.9, 3, every=int(ms * 24000),
                                            reset_bits=15000, recovery_bits=15000, tries=300, gap=1500)
        print("  driver looks every %.1f ms: %d of %d transfers right; answers %.1f to %.1f bit times  (%.0f s)" % (
            ms, good, of, lo, hi, time.time() - t0), flush=True)


def answers():
    seen = {}

    def note(kind, bus, end):
        for edge, _ in bus.answers():
            seen.setdefault(kind, []).append((edge - end) / BIT)

    for off in (-0.01, -0.005, -0.0025, 0.0, 0.0025, 0.005):          # the host's clock, 1% slow to 0.5% fast
        for lead in range(0, 16, 3):                                   # and where in a tick the packet begins
            def late(line):
                line.wave[:0] = [(0, 1)] * lead
                return line
            line, _, end = T.setup_then_data(off, T.REQUEST)
            note("ACK", T.Bus(late(line)).run(), end + lead)
            line, (end,) = T.in_token(off)
            note("NAK", T.Bus(late(line)).run(), end + lead)
            for payload in ([], [0x09, 0x02, 0x22, 0x00]):
                line, (end,) = T.in_token(off)
                bus = T.Bus(late(line))
                T.queue_data(bus, "DATA1", payload)
                note("data", bus.run(), end + lead)
            line, (end,) = T.in_token(off)
            bus = T.Bus(late(line))
            bus.dev.stall()
            note("STALL", bus.run(), end + lead)
            line, (end,) = T.in_token(off)
            bus = T.Bus(late(line))
            T.queue_data(bus, "DATA1", [1, 2, 3, 4])
            bus.b.bus.write(R.IRQ_FORCE, 1 << usb_device.UsbDevice.HOLD)        # as after a token for the device
            note("NAK, a packet held back", bus.run(), end + lead)
    for kind, times in seen.items():
        print("  %-24s %.2f to %.2f bit times" % (kind, min(times), max(times)))


if __name__ == "__main__":
    what = {"line": line, "corners": corners, "time": real_time, "answers": answers}
    if len(sys.argv) != 2 or sys.argv[1] not in what:
        sys.exit(__doc__)
    what[sys.argv[1]]()
