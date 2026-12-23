"""Check the USB workaround beyond SETUP, with every fixed early/late split."""
import argparse
import ctypes
from itertools import product
from pathlib import Path

from mimic import peers_usb as usb
from registered import Registered
from sweep import Bus
from traffic import Packet, REQUEST

ANSWER = bytes.fromhex("12 01 10 01 00 00 00 08")


class CableBus(Bus):
    peer = None

    def tick(self, *args, **kwargs):
        if self.peer:
            output = self.rtl.drives()
            driven = output >> 10 & 3
            pair = output >> 2 & 3
            a, b = self.peer.clock((pair & 1, pair >> 1) if driven else None)
            wanted = (pair if driven else a | b << 1) << 2
            self.level = wanted
            for pin in (2, 3):
                if not self.early[pin, wanted >> pin & 1]:
                    mask = 1 << pin
                    self.level = (self.level & ~mask) | (self.last & mask)
            self.last = wanted
        return super().tick(*args, **kwargs)


def read_descriptor(rtl, p, state, offset):
    bus = CableBus(rtl, p.idle)
    dev = p.setup(Registered(bus, 2, p.kind == "fs"))
    bus.idle(400 + offset)
    log, got = [], []
    bus.last = p.idle
    bus.early = dict(zip(product((2, 3), (0, 1)), state))
    script = usb.control_read(log, REQUEST, 0x5a, max_in=3)
    bus.peer = usb.Host(script, p.cpb, p.cpb)
    while not bus.peer.done:
        bus.idle(32)
        rec = dev.request()
        if rec:
            got.append(rec)
            if rec[0] == "SETUP":
                dev.queue("DATA1", ANSWER)
    assert got == [("SETUP", REQUEST), ("OUT", b"")], (state, offset, got)
    ack = usb.handshake("ACK")
    assert log == [("setup", ack), ("in", usb.data("DATA1", ANSWER)), ("status", ack)], log
    assert all(2 <= bits <= 6.5 for bits in bus.peer.turnaround)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("chip", type=Path)
    args = parser.parse_args()
    rtl = ctypes.CDLL(str(args.chip.resolve()))
    for kind, offsets in (("ls", 8), ("fs", 1)):
        packet = Packet(kind)
        for phase in range(offsets):
            for split in product((0, 1), repeat=4):
                read_descriptor(rtl, packet, split, phase)
        print(kind, offsets * 16, "control reads passed")
