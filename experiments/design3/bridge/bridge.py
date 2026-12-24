# SPDX-License-Identifier: Apache-2.0
"""Cold-start two chips and supply eight-byte reports only through Ethernet."""
from argparse import ArgumentParser
from gzip import compress
from hashlib import sha256
import json
import os
from pathlib import Path

from checked_udp import pages
from coupled import Wire, PROGRAMS, replay
from eth_10base_t import edges, frame
from mimic import regs
from mimic.drivers.usb_device import Control, UsbDevice
from mimic.store import StoreBus, StoreHost
from startup import ADDRESS, CONFIG, DEVICE, arm
from turnaround import TimedUDP
from udp_trial import datagram


class Preloaded(StoreHost):
    """Load the 32 pages once, before USB. The EP0 program lives in instruction RAM."""
    def stage(self):
        self.pending = {}
        for number, code in sorted(pages().items()):
            super().store_page(number, code)
            self.pending[number] = tuple(code.instructions)
        assert set(self.pending) == set(range(32))

    def store_page(self, page, prog):
        # The unchanged receiver loader must request exactly the staged pages.
        if self.pending.pop(page) != tuple(prog.instructions):
            raise ValueError("Different image at page " + str(page))


def start(quick):
    wire = Wire()
    h, d = wire.host, wire.device
    bus = StoreBus(d, wire.sample)
    driver = Preloaded(bus, d.n_sm)
    driver.stage()
    staged = len(d.raw)
    # Endpoint zero alone uses resident instructions. The old optional
    # interrupt module would occupy the receiver's pages 0, 1 and 31.
    device = UsbDevice(driver, PROGRAMS, dp=3, clk_hz=48_000_000, full_speed=True)
    control = Control(device, {(1, 0): DEVICE, (2, 0): CONFIG})
    task = arm(StoreHost(StoreBus(h, lambda: 8), h.n_sm), quick=quick)
    wire.clock = 0
    period, reset = (8192, 1) if quick else (48000, 11)
    through = (reset + task.frame)*period + 7000
    while wire.clock + 400 < through:
        bus.idle(32)
        control.poll()
    bus.idle(through - wire.clock)
    # SET_CONFIGURATION is accepted before the status stage. Wait out
    # that whole exchange. The offline reader verifies its actual ACK.
    assert control.configuration == 1 and device.addr == ADDRESS and device.sent()
    driver.clear()
    TimedUDP(driver, address=device.addr)
    assert not driver.pending and not set(d.raw[staged+5::16]) & {regs.STORE_PTR, regs.STORE_DATA}
    bus.idle(24)
    first = (reset + task.frame + 1)*period + 12
    assert wire.clock < first - 200, (wire.clock, first)
    return wire, bus, first, period


def samples(raw, i):
    """Independent receive clock. Each cycle has falling then rising input samples."""
    events = iter(edges(raw, start=504.7, ppm=(-100, 100, -100)[i], jitter=5, seed=819+i))
    event = next(events)
    level = 0
    for t in range(0, 6000*10417, 10417):
        while event and round(event[0]*1000) < t:
            _, level = event
            event = next(events, None)
        yield level << 6
    assert not event and level == 0


def inputs(first, period, reports):
    # Damage a live UDP payload bit, then give *that* Ethernet frame a good FCS.
    bad = bytearray(datagram(reports[0], 0x6ce7))
    bad[53] ^= 1
    last = 5 if period == 48000 else 7
    return {
        first-200: samples(frame(bytes(bad)), 0),
        first+2*period-200: samples(frame(datagram(reports[0], 0x94ba)), 1),
        first+last*period-12000: samples(frame(datagram(reports[1], 0xb2a3)), 2),
    }, first+(last+1)*period+6600


def connect(wire, incoming, stop, lose):
    """No software on either chip, only pin resolution and one optional ACK fault."""
    h, d = wire.host, wire.device
    network = iter(())
    driven = 0
    dropped = pending = dropping = False
    for clock in range(wire.clock, stop):
        if clock in incoming:
            network = incoming[clock]
        mid, rd = next(network, 0), next(network, 0)
        ho, do = h.pads_oe, d.pads_oe
        assert ho in (0, 12, 48, 60) and do in (0, 12) and not ho & do, clock
        pair = (d.pads_out if do else h.pads_out if ho & 12 else 8) & 12
        if do:
            driven += 1
        else:
            if driven > 300 and lose and not dropped:
                pending = True
            driven = 0
        if pending and ho & 12:
            pending, dropping, dropped = False, True, True
        if not ho & 12:
            dropping = False
        seen = 8 if dropping else pair
        h.step(pair)
        d.step(seen | rd, mid=seen | mid)
    # Decode the exact ACK interval from the retained recordings. If a
    # transfer was silent, preserve both traces for diagnosis as well.
    wire.clock = stop


def run(choose, *, quick=False, lose=True):
    wire, bus, first, period = start(quick)
    print("Both chips armed at clock", wire.clock, flush=True)
    reports = tuple(bytes(x) for x in choose())
    if len(reports) != 2 or any(len(x) != 8 for x in reports):
        raise ValueError("Supply two eight-byte reports")
    print("Ethernet inputs", *(x.hex() for x in reports), flush=True)
    schedule, stop = inputs(first, period, reports)
    connect(wire, schedule, stop, lose)
    # Read-only final diagnostics. These are the last three records on both tapes.
    flags = [bus.read(k) for k in (regs.IRQ, regs.FLEVEL, regs.PAGE_LOAD)]
    print("Stopped at clock", stop, "receiver status", list(map(hex, flags)), flush=True)
    return wire.host.raw, wire.device.raw, reports


def main():
    from audit_bridge import inspect
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, help="new output directory")
    parser.add_argument("--sim", required=True, action="append", type=Path, help="Vreplay_top, repeatable")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--reports", nargs=2, type=bytes.fromhex)
    source.add_argument("--random", action="store_true", help="choose both reports after arming")
    parser.add_argument("--no-loss", action="store_true", help="deliver the first ACK normally")
    parser.add_argument("--quick", action="store_true", help="shortened reset and frame period for debugging")
    args = parser.parse_args()
    args.out.mkdir()

    def choose():
        if args.random:
            return os.urandom(8), os.urandom(8)
        if args.reports is not None:
            return args.reports
        return map(bytes.fromhex, input("Enter two 16-digit hexadecimal reports > ").split())

    h, d, offered = run(choose, quick=args.quick, lose=not args.no_loss)
    for name, trace in (("host", h), ("device", d)):
        (args.out / (name + ".bin.gz")).write_bytes(compress(trace, compresslevel=2, mtime=0))
        print(name, len(trace)//16, "clocks", sha256(trace).hexdigest(), flush=True)
        for sim in args.sim:
            replay(sim.resolve(), trace)
            print(name, sim, "identical", flush=True)
    receipt = inspect(h, d, quick=args.quick, lose=not args.no_loss)
    assert receipt["reports"] == [x.hex() for x in offered]
    text = json.dumps(receipt, indent=2)
    (args.out / "receipt.json").write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    main()
