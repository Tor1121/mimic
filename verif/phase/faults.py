"""Flip one checksum bit before line coding at a known passing phase."""
import ctypes
from pathlib import Path
import sys
from unittest.mock import patch
import zlib

from sweep import events, samples, thresholds, trial
from traffic import Packet, USB, FRAME, CAN_ID, peers_usb, peers_can, peers_eth


def corrupted(kind):
    if kind in ("fs", "ls"):
        token = peers_usb.token("SETUP", 0x5a, 0)
        tail = USB[len(peers_usb.symbols(token)):]
        token[-1] ^= 1
        with patch("traffic.USB", peers_usb.symbols(token) + tail):
            return Packet(kind)
    if kind == "can":
        crc = peers_can.crc15
        with patch.object(peers_can, "crc15", lambda bits: crc(bits) ^ 1):
            bad = peers_can.frame29(CAN_ID, bytes(8))
        with patch("traffic.CAN", bad):
            return Packet(kind)
    send = peers_eth.Cable.send
    fcs = (zlib.crc32(FRAME) ^ 1).to_bytes(4, "little")

    def bad_fcs(cable, frame, gap):
        send(cable, frame, gap=gap, crc=fcs)

    with patch.object(peers_eth.Cable, "send", bad_fcs):
        return Packet(kind)


def check(root, layout):
    rtl = ctypes.CDLL(str((root/layout/"chip.so").resolve()))
    for corner in ("slow", "fast"):
        cuts = thresholds(root/f"{layout}-{corner}")
        kinds = ["ls", "fs", "can", "eth40"]
        if layout == "A":
            kinds.append("eth48")
        for kind in kinds:
            good, bad = Packet(kind), corrupted(kind)
            for mode in (["stock", "registered"] if good.usb else ["stock"]):
                results = [trial(rtl, p, samples(p, events(p, cuts, 0), 5000), mode)
                           for p in (good, bad)]
                print(layout, corner, kind, mode, *results)
                assert results == ["P", "MMM" if good.retry else "M"]


if __name__ == "__main__":
    check(Path(sys.argv[1]), sys.argv[2])
