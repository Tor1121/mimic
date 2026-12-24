# SPDX-License-Identifier: Apache-2.0
"""One reset. Fresh input frames and independently expected pins on RTL."""
import argparse
from hashlib import sha256
import os
from random import Random
import subprocess

from checked_udp import CheckedUDP
from eth_10base_t import edges, frame
from filtered_trial import changed, checksum, pseudo
from mimic import peers_usb as usb, regs
from mimic.store import StoreHost
from sweep import FORMAT, J, Tape, expect_usb, send_usb
from traffic import HALF, RD
from udp_trial import CAPTURE, REPORT, datagram


def cases(quick):
    yield "observed", CAPTURE, REPORT
    body = CAPTURE[:-4]
    for i in ([0, 137, 148, 198, 320, 361, 470] if quick else range(len(body)*8)):
        yield f"changed-bit-{i}", frame(changed(body, i//8, 1 << (i % 8))), None
    yield "fcs", changed(CAPTURE, 63), None
    yield "truncated", frame(body[:-1]), None
    yield "overlong", frame(body + b"\0"), None
    yield "marker", frame(datagram(REPORT, 3, marker=b"MIMIC-TX\x01\x08")), None
    yield "port", frame(datagram(REPORT, 4, dest=47001)), None
    neutral = bytes.fromhex("d77c000000000000")
    good = datagram(neutral, 0xb6bb)
    assert good[24:26] == bytes(2) and good[40:42] == b"\xff\xff"
    disabled = good[:40] + bytes(2) + good[42:]
    assert checksum(pseudo(disabled)) == 0
    yield "disabled-udp", frame(disabled), None
    yield "both-zeros", frame(good), neutral
    for ident in (0, 0xffff, 0xb6ba, 0xb6bc, 0x94ba, 0xb2a3):
        report = ident.to_bytes(2, "little") * 4
        yield f"id-{ident}", frame(datagram(report, ident)), report
    if not quick:
        for length in range(59):
            yield f"short-{length}", frame(body[:length]), None
        for extra in range(2, 5):
            yield f"extra-{extra}", frame(body + bytes(extra)), None
        rng = Random(7318)
        for byte in range(256):
            report = bytes([byte])*8
            yield f"report-{byte}", frame(datagram(report, 257*byte)), report
        for i in range(64):
            report = rng.randbytes(8)
            yield f"random-{i}", frame(datagram(report, rng.randrange(65536))), report


RX = {(a, b): FORMAT.pack(J | (b << RD), J | (a << RD), 1, 0, 0, J, 0)
      for a in (0, 1) for b in (0, 1)}


def incoming(bus, raw, n):
    now = level = 0
    start = 504.7 + (n % 24) * (500/48/24)
    source = iter(edges(raw, start=start, ppm=(-100, 100)[n % 2], jitter=5, seed=819+n))
    event = next(source)

    def sample():
        nonlocal event, now, level
        while event and round(1000*event[0]) < now:
            _, level = event
            event = next(source, None)
        now += HALF
        return level

    for _ in range(3000):
        bus.buf.extend(RX[sample(), sample()])
    assert not event and level == 0
    bus.idle(9000)


class Cable(Tape):
    def read(self, address):
        assert address == regs.MRX_CLOCK
        return self.check(address, 2)  # 48 MHz with tracking


def run(exe, quick):
    bus = Cable(J)
    CheckedUDP(StoreHost(bus))
    bus.idle(24)
    total = valid = sticky = pid = 0
    digest = sha256()
    with subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as core:
        try:
            for n, (label, raw, report) in enumerate(cases(quick)):
                incoming(bus, raw, n)
                if report is None:
                    sticky = 128
                bus.check(regs.IRQ, sticky | pid << 1 | (64 if report is not None else 0))
                bus.check(regs.FLEVEL, (1 << 24) | ((7 << 16) if report is not None else 0))
                send_usb(bus, usb.token("IN", 44, 1))
                if report is None:
                    expect_usb(bus, usb.handshake("NAK"), gap=11)
                else:
                    expect_usb(bus, usb.data(f"DATA{pid}", report), gap=12, lead=3)
                    bus.idle(12)
                    send_usb(bus, usb.handshake("ACK"))
                    pid ^= 1
                    valid += 1
                bus.idle(280)
                bus.check(regs.IRQ, sticky | pid << 1)
                bus.check(regs.FLEVEL, 1 << 24)
                total += len(bus.buf)//FORMAT.size
                digest.update(bus.buf)
                core.stdin.write(bus.buf)
                bus.buf.clear()
            core.stdin.close()
        except BrokenPipeError:
            pass
        result = core.stdout.read().decode().strip()
        if core.wait() or result != f"{total} clocks identical":
            raise RuntimeError(f"Sending {label}, {result}")
    print(valid, "DATA,", n+1-valid, "NAK,", result, digest.hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sim", default=os.environ.get("REPLAY_SIM"))
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args()
    if not args.sim:
        parser.error("set REPLAY_SIM or pass --sim")
    run(args.sim, args.quick)
