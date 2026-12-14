"""A Mimic chip (or the FPGA build of it) on an Ethernet cable, answering
`ping`, from a board running MicroPython.

    >>> import pico_fpga, eth_ping
    >>> host = pico_fpga.connect(clk_hz=40000000)
    >>> eth_ping.run(host)

The chip's clock must be 40 MHz: its Manchester receiver takes eight samples
of each 100 ns bit, two a clock. TD+ is chip GPIO `td` and TD- the next one;
the receive line is chip GPIO `rd` (flow/fpga/de10_standard/README.md has
the wiring).

On the computer, give the port an address next to ours and ping:

    sudo ip addr add 169.254.77.1/16 dev eth0      (Linux; the port's name varies)
    ping 169.254.77.77

What happens: the computer first asks "who has 169.254.77.77?" (ARP); the
chip receives the question, this script writes the answer, the chip sends
it. Then the pings come, and each goes back with "request" changed to
"reply". The chip does the 10 Mbit/s part: finding the bits, the CRC both
ways, the link pulses in between. This script does the part that has all
the time in the world.

Ran on a DE10-Standard on December 13, 2026, against a Windows laptop's
network adapter: 299 pings of 300 answered (flow/fpga/de10_standard/README.md, "On the board").
sw/tests/test_eth_ping.py runs it against a modelled computer.

Limits: one frame at a time, of up to 100 bytes in and 104 out. A plain
`ping` fits (98 bytes); `ping -s 100` does not. While the script is busy
with one frame the chip takes no other, so with much other traffic on the
cable a ping is lost now and then. And after its own frame the chip is
deaf until this script has told it to listen again, three SPI transfers
later: a computer that pings the moment it has our ARP answer loses that
first ping.
"""
import programs
from mimic.drivers.ethernet import Ethernet

MAC = b"\x02\x00Mimc"                            # a locally administered address
IP = bytes([169, 254, 77, 77])                   # a link-local address: no router is asked

TX = {"relay": programs.relay, "ethernet_tx": programs.ethernet_tx}
RX = {"ethernet_rx": programs.ethernet_rx}


def _sum16(data):
    """The Internet checksum: sixteen-bit words added with the carries
    folded back in, then inverted."""
    if len(data) % 2:
        data = data + b"\x00"
    total = 0
    for i in range(0, len(data), 2):
        total += (data[i] << 8) | data[i + 1]
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return total ^ 0xFFFF


def answer(frame, mac=MAC, ip=IP):
    """The frame to send in answer to one that arrived, or None. Two things
    get an answer: an ARP request for our address, and an ICMP echo request
    (a ping) to it."""
    if len(frame) < 42:
        return None
    kind = frame[12:14]
    if kind == b"\x08\x06":                      # ARP
        arp = frame[14:42]
        if arp[:8] != b"\x00\x01\x08\x00\x06\x04\x00\x01" or arp[24:28] != ip:
            return None                          # not Ethernet/IPv4, not a request, or not for us
        return (arp[8:14] + mac + b"\x08\x06" + b"\x00\x01\x08\x00\x06\x04\x00\x02"
                + mac + ip + arp[8:18])
    if kind == b"\x08\x00":                      # IPv4
        head = (frame[14] & 15) * 4
        total = (frame[16] << 8) | frame[17]
        if frame[14] >> 4 != 4 or head < 20 or 14 + total > len(frame) or total < head + 8:
            return None
        packet = frame[14:14 + total]
        if packet[9] != 1 or packet[16:20] != ip or _sum16(packet[:head]) != 0:
            return None                          # not ICMP, not for us, or damaged
        if (packet[6] & 0x3F) or packet[7]:
            return None                          # a fragment
        icmp = packet[head:]
        if icmp[0] != 8 or icmp[1] != 0 or _sum16(icmp) != 0:
            return None                          # not an echo request
        icmp = b"\x00\x00\x00\x00" + icmp[4:]
        check = _sum16(icmp)
        icmp = b"\x00\x00" + bytes([check >> 8, check & 0xFF]) + icmp[4:]
        # the IP header with the two addresses changed over: its checksum stays as it is
        return (frame[6:12] + mac + kind + packet[:12] + packet[16:20] + packet[12:16]
                + packet[20:head] + icmp)
    return None


def run(host, td=4, rd=6, log=print, count=None, wait=None, pulse_log2=18):
    """Answer what arrives, for ever, or until `count` answers have gone.
    wait: called while there is nothing to do (a pause, on a board).
    pulse_log2: see mimic.drivers.ethernet.Ethernet."""
    host.clear()                    # whatever ran before this
    eth = Ethernet(host, TX, RX, td, rd, pulse_log2)
    eth.listen()
    done = 0
    while count is None or done < count:
        got = eth.poll()
        if got is None:
            if wait is not None:
                wait()
            continue
        frame, good = got
        reply = answer(frame) if good else None
        if reply is not None and len(reply) <= eth.TX_MAX:
            eth.send(reply)
            eth.listen()                 # at once: the computer's next frame may be microseconds away
            done += 1
            log("answered", "ARP" if reply[12:14] == b"\x08\x06" else "ping", "from",
                ".".join(str(v) for v in (frame[28:32] if reply[12:14] == b"\x08\x06" else frame[26:30])))
        else:
            eth.listen()
    return eth
