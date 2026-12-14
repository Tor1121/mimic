"""10 Mbit Ethernet from a Mimic chip (or the FPGA build of it), from a board
running MicroPython: a small UDP packet to everybody, once a second.

    >>> import pico_fpga, eth_demo
    >>> host = pico_fpga.connect(clk_hz=20000000)
    >>> eth_demo.run(host)

The chip's clock must be 20 MHz (a bit is two clocks). TD+ is chip GPIO
`td`, TD- the next one; they go to pins 1 and 2 of an Ethernet plug
(flow/fpga/de10_standard/README.md has the wiring and its limits).

On the computer the packets show in Wireshark, or with

    nc -ul 4660                 (Linux, macOS)

They come from 169.254.77.77, port 4660, to 255.255.255.255, port 4660.
Between packets the chip sends link pulses, so the computer's port shows a
link (10 Mbit/s, half duplex) as long as this runs.

Ran on a DE10-Standard on December 13, 2026: a network adapter took the
link and the frames, and a socket on the computer printed the packets
(flow/fpga/de10_standard/README.md, "On the board"). The same driver sends
frames that a decoder checks bit by bit in sw/tests/test_ethernet.py.

Sending only: the chip does not listen, so it will not answer a ping or an
ARP request, and it does not notice collisions.
"""
import time

import programs
from mimic.drivers.ethernet import EthernetTx

MAC = b"\x02\x00Mimc"                           # a locally administered address
SOURCE, PORT = bytes([169, 254, 77, 77]), 4660   # a link-local address: no router is asked
MOST = 144 - 14 - 20 - 8                         # payload bytes that fit one frame

_sleep_ms = getattr(time, "sleep_ms", None) or (lambda ms: time.sleep(ms / 1000))    # MicroPython, or not

PROGS = {"relay": programs.relay, "ethernet_tx": programs.ethernet_tx}


def _sum16(data):
    """The Internet checksum: sixteen-bit words added with the carries
    folded back in, then inverted."""
    total = 0
    for i in range(0, len(data), 2):
        total += (data[i] << 8) | data[i + 1]
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return total ^ 0xFFFF


def udp_frame(payload, count=0):
    """An Ethernet frame (without its CRC, which the chip appends) carrying
    one UDP datagram to the broadcast address."""
    if len(payload) > MOST:
        raise ValueError("at most %d bytes fit one frame" % MOST)
    udp = bytes([PORT >> 8, PORT & 0xFF, PORT >> 8, PORT & 0xFF,
                 (8 + len(payload)) >> 8, (8 + len(payload)) & 0xFF, 0, 0]) + payload      # checksum 0: not used
    total = 20 + len(udp)
    ip = bytes([0x45, 0, total >> 8, total & 0xFF, count >> 8 & 0xFF, count & 0xFF, 0x40, 0,   # do not fragment
                64, 17, 0, 0]) + SOURCE + bytes([255, 255, 255, 255])
    check = _sum16(ip)
    ip = ip[:10] + bytes([check >> 8, check & 0xFF]) + ip[12:]
    return bytes([0xFF] * 6) + MAC + bytes([0x08, 0x00]) + ip + udp


def run(host, td=4, log=print, count=None, text="Hello from Mimic"):
    host.clear()                    # whatever ran before this
    eth = EthernetTx(host, PROGS, td)
    n = 0
    while count is None or n < count:
        eth.send(udp_frame(("%s, packet %d\n" % (text, n)).encode(), n))
        log("sent packet", n)
        n += 1
        _sleep_ms(1000)
    return eth
