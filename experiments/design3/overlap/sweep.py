# SPDX-License-Identifier: Apache-2.0
"""Independent pad expectations streamed to the existing RTL replay harness.

Each protocol gets one reset. Change the program through host writes
between cases. Record every driven clock and every enable, even at idle.
The register bus here is direct. Use overlap_pins for the SPI bus.
"""
import argparse
from functools import lru_cache
from hashlib import sha256
import os
from random import Random
from struct import Struct
import subprocess

from live48 import DM, DP, PAIR, Endpoint
from mimic import isa, peers_usb as usb, regs
from mimic.store import StoreHost
from solo import Solo


FORMAT = Struct("<HHBBIHBxxx")  # verif/replay/replay.cpp
J = 1 << DP
TD = 4
TX_PAIR = 3 << TD


def clock(pins=0, out=0, enable=0, *, flags=0, address=0, word=0):
    return FORMAT.pack(pins, 0, flags, address, word & 0xffffffff, out, enable)


class Tape:
    """One host command every five clocks and checked read responses."""
    def __init__(self, pins=0):
        self.buf = bytearray()
        self.pins, self.out = pins, 0

    def idle(self, count):
        self.buf.extend(clock(self.pins, self.out) * count)

    def write(self, address, value):
        self.buf.extend(clock(self.pins, self.out, flags=2, address=address, word=value))
        if address == regs.sm_reg(2, regs.SM_INSTR) and value == isa.encode_set(isa.SET_PINS, 2):
            self.out = J
        self.idle(4)

    def check(self, address, value):
        self.buf.extend(clock(self.pins, self.out, flags=12, address=address, word=value))
        self.idle(4)
        return value

    def read(self, address):
        # Just before the report is queued. SM1 still holds one word.
        # SM2 is joined in the TX direction and its RX capacity is zero.
        if address == regs.IRQ:
            return self.check(address, 0)
        assert address == regs.FSTAT
        return self.check(address, (13 << regs.FSTAT_TXEMPTY_LSB)
                          | (15 << regs.FSTAT_RXEMPTY_LSB) | (4 << regs.FSTAT_RXFULL_LSB))


def send_usb(bus, packet):
    for m, p in usb.symbols(packet):
        bus.buf.extend(clock(m << DM | p << DP, J) * 4)


def expect_usb(bus, packet, gap, lead=2):
    bus.idle(gap)
    bus.buf.extend(clock(J, J, PAIR) * lead)
    old = J
    for m, p in usb.symbols(packet):
        level = m << DM | p << DP
        bus.buf.extend(clock(old, level, PAIR) + clock(level, level, PAIR)*3)
        old = level
    assert old == J


def poll(host, index):
    bus = host.bus
    addr, ep = divmod(index, 16)
    report = bytes([0xff, index & 255, addr, ep, 0, 0xfe, 0x3f, 0xc0])
    toggle = (addr ^ ep) & 1
    host.set_enabled(6, False)
    port = Endpoint(host, addr, ep)
    port.queue(report, toggle)
    bus.idle(16)
    # A valid but misaddressed request must leave the report available.
    send_usb(bus, usb.token("IN", addr ^ 1, ep))
    bus.idle(40)
    bus.check(regs.IRQ, 1 << 6)
    token = usb.token("IN", addr, ep)
    send_usb(bus, token)
    expect_usb(bus, usb.data("DATA%d" % toggle, report), gap=14)
    bus.idle(8)
    ack = usb.handshake("ACK")
    send_usb(bus, ack)
    bus.idle(12)
    send_usb(bus, token)
    expect_usb(bus, usb.handshake("NAK"), gap=13)
    bus.idle(48)
    bus.check(regs.IRQ, 1 << 1)
    pairs = usb.symbols(ack)[:-3]
    bus.check(regs.sm_reg(2, regs.SM_DBG_ISR),
              sum((m + 2*p) << (2*i) for i, (m, p) in enumerate(pairs)))
    bus.check(regs.FLEVEL, 1 << 8)


def check_fcs(body):
    """Bitwise reference independent of the host's crc32 call."""
    register = 0xffffffff
    for octet in body:
        register ^= octet
        for _ in range(8):
            register = (register >> 1) ^ (0xedb88320 if register & 1 else 0)
    return (~register & 0xffffffff).to_bytes(4, "little")


def edge(half_bits):
    return (12*half_bits + 2)//5


@lru_cache(maxsize=1280)
def manchester(octet, phase):
    """One byte on an independent rounded 10 Mbit/s time base."""
    records = bytearray()
    for i in range(16):
        value = octet >> (i//2) & 1
        pair = 1 if value == i % 2 else 2
        span = edge(phase+i+1) - edge(phase+i)
        records.extend(clock(0, pair << TD, TX_PAIR)*span)
    return records


def transmit(host, size):
    bus = host.bus
    body = Random(size).randbytes(size)
    host.set_enabled(8, False)
    sender = Solo(host, body)
    host.clkdiv_restart(8)
    bus.buf.extend(clock(1 << 7)*8)
    bus.idle(2)
    bus.buf.extend(clock(0, 0, TX_PAIR)*7)
    raw = b"\x55"*7 + b"\xd5" + body + check_fcs(body)
    for i, octet in enumerate(raw):
        bus.buf.extend(manchester(octet, 16*i % 5))
    n = 16*len(raw)
    bus.buf.extend(clock(0, 1 << TD, TX_PAIR)*(edge(n+6) - edge(n)))
    bus.buf.extend(clock(0, 0, TX_PAIR)*(edge(n+7) - edge(n+6)))
    bus.idle(48)
    bus.check(regs.sm_reg(3, regs.SM_ADDR), sender.park)
    bus.check(regs.FLEVEL, 0)
    bus.check(regs.IRQ, 0)
    bus.check(regs.STREAM_TX, 3 << 28)


def check(exe, usb_case, cases):
    label = "IN tokens" if usb_case else "Ethernet lengths"
    bus = Tape(J if usb_case else 0)
    host = StoreHost(bus)
    total = 0
    digest = sha256()
    launch = poll if usb_case else transmit
    with subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as core:
        try:
            for value in cases:
                launch(host, value)
                assert len(bus.buf) % FORMAT.size == 0
                total += len(bus.buf)//FORMAT.size
                digest.update(bus.buf)
                core.stdin.write(bus.buf)
                bus.buf.clear()
            core.stdin.close()
        except BrokenPipeError:
            pass
        status = core.stdout.read().decode().strip()
        if core.wait() or status != "%d clocks identical" % total:
            raise RuntimeError("%s, sending %d, %s" % (label, value, status))
    print(len(cases), label, status, digest.hexdigest(), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sim", default=os.environ.get("REPLAY_SIM"))
    parser.add_argument("--only", choices=["usb", "ethernet"])
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args()
    if not args.sim:
        parser.error("set REPLAY_SIM or pass --sim")
    if args.only != "ethernet":
        check(args.sim, True, [0, 705, 2015, 2033, 2047] if args.quick else range(2048))
    if args.only != "usb":
        check(args.sim, False, list(range(60, 65)) + [1514] if args.quick else range(60, 1515))
