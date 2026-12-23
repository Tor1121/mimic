"""Exercise independent one-clock delays on every transition of both USB pads."""
import argparse
import csv
import ctypes
import random
from collections import Counter
from itertools import product
from pathlib import Path

from sweep import Bus, Host
from usb_split import (ACK, ADDR, DESC, NAK, PROGRAMS, REPORT, Control, Keyboard,
                       UsbDevice, enumerate_all, receive, report, usb)


class Cable:
    def __init__(self, probability, seed):
        self.peer = None
        self.count = 0
        self.last = 2
        self.probability = probability
        self.rng = random.Random(seed)

    def sample(self, oe, out):
        self.count += 1
        assert self.count < 300000, "timeout"
        if self.peer is None:
            return 8
        assert oe in (0, 12), "drive"
        device = (out >> 2 & 1, out >> 3 & 1) if oe else None
        a, b = self.peer.clock(device)
        if oe:
            assert (a, b) == (0, 1), "collision"
        current = (out >> 2 & 3) if oe else a | b << 1
        changed = self.last ^ current
        self.last = current  # Compare raw levels so a deferred edge cannot draw twice.
        for pin in (1, 2):
            if changed & pin and self.rng.random() < self.probability:
                current ^= pin
        return current << 2


class Peer(usb.Host):
    """Remember SETUP and DATA0 so a timeout can repeat just this transaction."""
    def __init__(self, script, bit, ppm, retry):
        self.setup = None
        self.number = 0
        self.misses = []
        self.recovered = []
        self.retry = retry
        super().__init__(script, bit * (1 + ppm/1e6), bit)

    def send(self, bits):
        if bits[:8] == usb.pid_bits("SETUP"):
            self.number += 1
            self.setup = bits
        elif self.setup is not None:
            assert bits[:8] == usb.pid_bits("DATA0")
            self.payload = bits
        yield from super().send(bits)

    def receive(self):
        before = len(self.turnaround)
        answer = yield from super().receive()
        if self.setup is not None:
            # Retry only silence. A malformed packet can also decode to None.
            if answer is None and len(self.turnaround) == before:
                self.misses.append(self.number)
                if self.retry:
                    yield from self.idle(40)
                    yield from super().send(self.setup)
                    yield from self.idle(3)
                    yield from super().send(self.payload)
                    answer = yield from super().receive()
                    if answer == ACK:
                        self.recovered.append(self.number)
            self.setup = None
        return answer


def trial(connect, wire, full, keyboard, ppm, registered, retry):
    host = connect(wire)
    dev = UsbDevice(host, PROGRAMS, 3 if full else 2, 48000000 if full else 24000000,
                    full_speed=full, interrupt_in=1 if keyboard else None,
                    registered_input=registered)
    levels = 0
    if keyboard:
        keys = Keyboard(dev, 0x1209, 1)
        control = keys.control
    else:
        control = Control(dev, DESC)

    def script(h):
        nonlocal levels
        yield from enumerate_all(h)
        if keyboard:
            got = yield from usb.control(h, ADDR, [0x81, 6, 0, 34, 0, 0, 255, 0])
            assert got == REPORT, "report-descriptor"
            yield from receive(h, 1, usb.data("DATA0", report(0)), "initial")
            levels = 5
            yield from receive(h, 1, usb.data("DATA1", report(5)), "press", False)
            yield from receive(h, 1, NAK, "press-lost-ack")
            levels = 0
            yield from receive(h, 1, usb.data("DATA0", report(0)), "release")
        yield from h.idle(64)

    bit = 4 if full else 16
    h = wire.peer = Peer(script, bit, ppm, retry)
    while not h.done:
        host.bus.idle(64)
        if keyboard:
            keys.poll(levels, wire.count // 48000)
        else:
            control.poll()
    assert dev.addr == ADDR and control.configuration == 1, "configuration"
    assert not h.babble and h.turnaround, "no-reply"
    assert 2 <= min(h.turnaround) <= max(h.turnaround) <= (7.5 if full else 6.5), "turnaround"


def run(chip, output, modes, profiles, retries):
    if not __debug__:
        raise RuntimeError("assertions must be enabled")
    rtl = ctypes.CDLL(str(chip.resolve()))

    def connect(wire):
        return Host(Bus(rtl, wire))

    regressions = []
    with output.open("w") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow("mode profile probability bit_time_ppm seed retry missed recovered result".split())
        for mode, profile, retry in product(modes, profiles, retries):
            full = profile != "low"
            delta = 500 if full else 2500
            counts = Counter()
            for p, ppm, seed in product((0.02, 0.5), (-delta, 0, delta), range(8)):
                wire = Cable(p, seed)
                try:
                    trial(connect, wire, full, profile == "keyboard", ppm, mode == "registered", retry)
                    result = "P"
                except AssertionError as error:
                    if not str(error) or wire.peer is None:
                        raise
                    result = str(error)
                key = (mode, profile, p, ppm, seed, retry)
                misses, recovered = wire.peer.misses, wire.peer.recovered
                writer.writerow((*key, " ".join(map(str, misses)), " ".join(map(str, recovered)), result))
                counts[result] += 1
                # Permit the known first-attempt misses. Require an ACK on
                # the repeat and completion of the entire transaction list.
                if mode == "registered":
                    known = (full and p == 0.02 and ppm == 500 and seed in (1, 6)
                             and not retry and misses == [3]
                             and result == "device, two packets no ACK for SETUP")
                    if (result != "P" and not known) or (retry and misses != recovered):
                        regressions.append(key)
            print(mode, profile, retry, counts, flush=True)
    if regressions:
        raise SystemExit(f"unexpected registered failures {regressions}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("chip", type=Path)
    cli.add_argument("output", type=Path)
    for flag, values in (("--modes", ["registered", "stock"]),
                         ("--profiles", ["full", "keyboard", "low"]),
                         ("--retries", [0, 1])):
        cli.add_argument(flag, nargs="+", type=type(values[0]), choices=values, default=values)
    args = cli.parse_args()
    run(args.chip, args.output, args.modes, args.profiles, args.retries)
