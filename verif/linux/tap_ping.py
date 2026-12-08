#!/usr/bin/env python3
"""Linux's own network stack pings the simulated chip.

    sudo env "PATH=$PATH" python3 verif/linux/tap_ping.py [--count 3] [--spi 8] [--ipv6] [--udp]

A TAP device is a network card made of software: what the kernel sends out
of it, this program reads as Ethernet frames, and what this program writes
into it, the kernel receives as if from a cable. Here the cable ends at the
reference model of the chip:

    ping (Linux)  <->  kernel: ARP, IP, ICMP  <->  TAP "mimic0"
                                                      |  frames
                 this program: each frame from the kernel is put on a
                 modelled 10BASE-T line (preamble, Manchester code, CRC-32),
                 and what the chip drives on its pair is decoded back
                                                      |  pad levels, 80 a microsecond
    the model of the chip at 40 MHz, running ethernet_rx.pio and
    ethernet_tx.pio, with sw/board/eth_ping.py as its host over the bus

Nothing on the Linux side is ours: the kernel asks who has 169.254.77.77
(ARP), believes the chip's answer, sends echo requests and checks the
replies' checksums; `ping` prints what came back.

The model runs far slower than the chip, so the times `ping` prints are
those of the simulation, seconds instead of a fraction of a millisecond.
The kernel is told to wait longer for an ARP answer for the same reason,
and `ping` to wait longer between requests when the model is at its
slowest. In the model's own time the computer is as quick as the standard
allows: a frame the kernel has ready goes on the line 9.6 microseconds
after the one before, whatever the chip's host is doing at that moment.

--spi N puts the host script behind the chip's SPI port at N clocks a bit,
as on a board (8 is the fastest the chip allows). A slow host has not set
the chip listening again when the kernel's first request follows the ARP
answer: that request is then lost and the later ones are answered, which
is the limit docs/eth-rx-notes.md names. The run passes if exactly that
happens, and says so.

--ipv6 leaves IPv6 on for the device: the kernel then sends frames nobody
asked for (neighbour discovery, multicast reports), which the chip has to
leave alone. Off by default, so that a run is the same every time.

With --udp the chip sends instead (sw/board/eth_demo.py, the 20 MHz
sending-only set-up) and a UDP socket of this machine receives the
datagrams: the kernel has then checked the IP header of each.

Needs root (to make the device) and Linux. Exit status 0: every ping was
answered, or every datagram arrived.
"""
import argparse
import fcntl
import os
import pathlib
import re
import select
import socket
import struct
import subprocess
import sys
import zlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "sw"))
sys.path.insert(0, str(ROOT / "sw" / "board"))
sys.path.insert(0, str(ROOT / "sw" / "tests"))

import eth_demo                                                   # noqa: E402
import eth_ping                                                   # noqa: E402
from mimic.peers_eth import Cable                                 # noqa: E402
from test_ethernet_rx import RD, TD, bursts, frame_in, pair       # noqa: E402
from util import Bench                                            # noqa: E402

VERBOSE = False
DEV = "mimic0"
PC_IP = "169.254.77.1"
CHIP_IP = ".".join(str(v) for v in eth_ping.IP)


def sh(*cmd):
    subprocess.run(cmd, check=True)


class Tap:
    """The software network card, with an address in the chip's network."""

    def __init__(self, ipv6=False):
        self.fd = os.open("/dev/net/tun", os.O_RDWR | os.O_NONBLOCK)
        fcntl.ioctl(self.fd, 0x400454CA, struct.pack("16sH", DEV.encode(), 0x0002 | 0x1000))    # a TAP, frames as they are
        sh("ip", "addr", "add", PC_IP + "/24", "dev", DEV)
        # The model takes seconds for what the chip does in microseconds:
        # the kernel must not give up on its ARP question after one second.
        for knob, value in (("retrans_time_ms", 60000), ("mcast_solicit", 3)):
            with open("/proc/sys/net/ipv4/neigh/%s/%s" % (DEV, knob), "w") as f:
                f.write(str(value))
        off = "/proc/sys/net/ipv6/conf/%s/disable_ipv6" % DEV
        if not ipv6 and os.path.exists(off):
            with open(off, "w") as f:
                f.write("1")
        sh("ip", "link", "set", DEV, "up")

    def read(self):
        """A frame the kernel wants sent, or None."""
        try:
            return os.read(self.fd, 2048)
        except BlockingIOError:
            return None

    def write(self, frame):
        os.write(self.fd, frame)

    def close(self):
        os.close(self.fd)                                  # the device goes with it


class Line:
    """Between the TAP and the model's pads. Every 64 clocks of the model,
    whatever the host script is doing at that moment, it hands the kernel
    each frame the chip has finished and puts the kernel's next frame on
    the line if the line is free. (The computer does not wait for the
    chip's host to be ready, so neither does this.)"""

    def __init__(self, tap, cable, done):
        self.tap, self.cable, self.done = tap, cable, done
        self.b, self.since, self.clocks = None, 0, 0
        self.waiting, self.to_chip, self.from_chip, self.pulses, self.too_long = [], [], [], 0, 0

    def pads(self):
        """The model asks for its pads at every clock: the line's level."""
        self.clocks += 1
        if self.clocks % 64 == 0 and self.b is not None:
            self.service()
        return self.cable.sample() << RD

    def note(self, what, frame):
        if VERBOSE:
            print("%9.1f us  %-24s %s, %d bytes" % (self.b.model.cycle * 0.025, what, describe(frame), len(frame)),
                  file=sys.stderr)

    def step(self):
        """For the host script while it has nothing to do."""
        self.b.run(64)
        if self.done():
            raise Finished

    def service(self):
        b = self.b
        wave = pair(b, self.since)
        found = bursts(wave)
        if not found:
            self.since = len(b.out)                        # nothing driven: nothing to keep
        for start, burst in found:
            if start + len(burst) + 4 >= len(wave):        # still being sent
                break
            self.since += start + len(burst)
            if len(burst) < 64:                            # a link pulse
                self.pulses += 1
                break
            raw = frame_in(burst)
            assert raw[:8] == bytes([0x55] * 7 + [0xD5]), "the chip's preamble"
            assert raw[-4:] == zlib.crc32(raw[8:-4]).to_bytes(4, "little"), "the chip's CRC"
            self.from_chip.append(raw[8:-4])
            self.note("chip -> kernel", raw[8:-4])
            self.tap.write(raw[8:-4])                      # a network card strips preamble and CRC
            break
        while True:
            frame = self.tap.read()
            if frame is None:
                break
            self.waiting.append(frame)
            self.note("kernel has ready", frame)
        if self.waiting and not self.cable.busy():
            frame = self.waiting.pop(0)
            frame += bytes(max(0, 60 - len(frame)))        # a network card pads to the least length
            self.to_chip.append(frame)
            self.note("on the line to the chip", frame)
            if len(frame) > 1514:
                self.too_long += 1
            else:
                self.cable.send(frame, gap=9600)           # the gap the standard asks for, no more


class Finished(Exception):
    pass


def describe(frame):
    kind = frame[12:14]
    if kind == b"\x08\x06":
        return "ARP " + ("request" if frame[21] == 1 else "reply")
    if kind == b"\x08\x00":
        proto = {1: "ICMP", 2: "IGMP", 17: "UDP"}.get(frame[23], "protocol %d" % frame[23])
        if frame[23] == 1:
            proto += {8: " echo request", 0: " echo reply"}.get(frame[34], " type %d" % frame[34])
        return "IPv4 " + proto
    if kind == b"\x86\xdd":
        return "IPv6"
    return "type %s" % kind.hex()


def ping(count, spi=None, patience=60, interval=None, ipv6=False):
    # The model is slower than the chip, far slower with the SPI port in
    # it. `ping` waits a second between its requests by the clock on the
    # wall; with a longer wait the model has finished one exchange before
    # the next request comes, as the chip would have.
    interval = interval or (max(2, spi) if spi else 1)
    tap = Tap(ipv6)
    cable = Cable(seed=4)
    how = {"spi": True, "clk_per_bit": spi} if spi else {}
    proc = []

    def done():
        # `ping` is started when the host script first has nothing to do:
        # the chip is then set up and listening, as a device is by the time
        # somebody pings it.
        if not proc:
            proc.append(subprocess.Popen(
                ["ping", "-n", "-c", str(count), "-i", str(interval), "-W", str(patience), "-I", DEV, CHIP_IP],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True))
        return proc[0].poll() is not None
    line = Line(tap, cable, done)
    b = line.b = Bench(pads=line.pads, mid=lambda: cable.sample() << RD, **how)
    line.since = len(b.out)
    log = []
    try:
        eth_ping.run(b.host, TD, RD, log=lambda *a: log.append(" ".join(a)), wait=line.step)
    except Finished:
        pass
    out = proc[0].stdout.read()
    neigh = subprocess.run(["ip", "neigh", "show", "dev", DEV], capture_output=True, text=True).stdout
    tap.close()

    print(out)
    print("What the kernel sent to the chip: " + ", ".join(
        "%d x %s" % (n, k) for k, n in sorted(count_kinds(line.to_chip).items())))
    print("What the chip sent back:          " + ", ".join(
        "%d x %s" % (n, k) for k, n in sorted(count_kinds(line.from_chip).items())))
    print("Link pulses from the chip in between: %d" % line.pulses)
    print("The chip's host script: " + "; ".join(log))
    print("The kernel's table of neighbours: " + neigh.strip())
    print("%d clocks of the model (%.1f ms of the chip's time); the host script reaches the chip %s"
          % (b.model.cycle, b.model.cycle * 25e-6,
             "through the SPI port, %d clocks a bit" % spi if spi else "at its register bus, with no SPI between"))

    m = re.search(r"(\d+) packets transmitted, (\d+) received", out)
    mac = ":".join("%02x" % v for v in eth_ping.MAC)
    answered = sorted(int(n) for n in re.findall(r"bytes from [0-9.]+: icmp_seq=(\d+)", out))
    sane = m is not None and int(m.group(1)) == count and mac in neigh and "errors" not in out and "DUP" not in out
    if sane and answered == list(range(1, count + 1)):
        print("PASS: %d of %d pings answered, to the kernel's satisfaction" % (count, count))
        return True
    if sane and spi and count > 1 and answered == list(range(2, count + 1)):
        # The known limit (docs/eth-rx-notes.md, "What it does not do"): the
        # kernel sends its first request 9.6 microseconds after the chip's
        # ARP answer, and the host script, with SPI between it and the chip,
        # has not yet set the chip listening again.
        print("PASS: pings 2 to %d answered; the first was lost, the documented limit with the host behind SPI"
              % count)
        return True
    print("FAIL: answered %r of 1 to %d" % (answered, count))
    return False


def count_kinds(frames):
    out = {}
    for f in frames:
        out[describe(f)] = out.get(describe(f), 0) + 1
    return out


def udp(count):
    """The chip sends, a socket of this machine receives."""
    from mimic.drivers.ethernet import EthernetTx
    tap = Tap()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, DEV.encode())
    sock.bind(("", eth_demo.PORT))
    b = Bench()
    eth = EthernetTx(b.host, eth_demo.PROGS, TD)
    since, got = len(b.out), []
    for n in range(count):
        text = b"Hello from Mimic, packet %d\n" % n
        eth.send(eth_demo.udp_frame(text, n))
        for _ in range(4000):
            b.run(64)
            wave = pair(b, since)
            found = [(s, x) for s, x in bursts(wave) if s + len(x) + 4 < len(wave)]
            if not found:
                continue
            start, burst = found[0]
            since += start + len(burst)
            if len(burst) < 64:
                continue
            raw = frame_in_20mhz(burst)
            assert raw[-4:] == zlib.crc32(raw[8:-4]).to_bytes(4, "little"), "the chip's CRC"
            tap.write(raw[8:-4])
            break
        if select.select([sock], [], [], 5)[0]:
            data, sender = sock.recvfrom(2048)
            got.append((data, sender))
            print("received %r from %s, port %d" % (data, sender[0], sender[1]))
        else:
            print("datagram %d did not arrive" % n)
    tap.close()
    want = [(b"Hello from Mimic, packet %d\n" % n, (".".join(str(v) for v in eth_demo.SOURCE), eth_demo.PORT))
            for n in range(count)]
    ok = got == want
    print("PASS: %d of %d datagrams came out of a socket of this machine" % (count, count) if ok else "FAIL")
    return ok


def frame_in_20mhz(burst):
    """As test_ethernet_rx.frame_in, for the sending-only set-up: two clocks
    a bit, one for each half."""
    bits, i = [], 0
    while i < len(burst) and burst[i][0] == burst[i][1]:      # the pair at rest before the first bit
        i += 1
    while i + 2 <= len(burst):
        a, c = burst[i], burst[i + 1]
        if not (a[0] != a[1] and c[0] != c[1] and a[0] != c[0]):
            break
        bits.append(c[0])
        i += 2
    return bytes(sum(bits[k + j] << j for j in range(8)) for k in range(0, len(bits) - 7, 8))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--count", type=int, default=3)
    ap.add_argument("--udp", action="store_true")
    ap.add_argument("--spi", type=int, metavar="N", help="the host script behind the SPI port, N clocks a bit (8 or more)")
    ap.add_argument("--ipv6", action="store_true", help="leave IPv6 on: the kernel then sends frames nobody asked for")
    ap.add_argument("--interval", type=float, help="seconds between pings, by the clock on the wall")
    ap.add_argument("--verbose", action="store_true", help="every frame with the chip's time, as it happens")
    args = ap.parse_args()
    VERBOSE = args.verbose
    if os.geteuid() != 0:
        sys.exit("needs root: a TAP device cannot be made without")
    sys.exit(0 if (udp(args.count) if args.udp else ping(args.count, args.spi, interval=args.interval, ipv6=args.ipv6)) else 1)
