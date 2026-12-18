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
"reply". The chip checks the incoming CRC and sends link pulses. This
script pads the reply and computes its FCS before queuing it.

Machine 0 receives one frame (up to 1,518 bytes including FCS) into
store words 0..760. It is rearmed before we compose a reply, so one new
frame can arrive even while machines 1..3 send. Until we read that frame
and rearm, further frames pass by. A reply must fit 100 bytes before
FCS. A plain ping fits (98 bytes), ping -s 100 does not.

The earlier FIFO path (store=False) answered 299 pings of 300 on the
DE10-Standard on December 13, 2026. See sw/tests/test_ping_store.py for
the store path on the model and Verilog replay.
"""
import programs
from mimic.drivers.ethernet import ConcurrentEthernet, Ethernet

MAC = b"\x02\x00Mimc"                            # a locally administered address
IP = bytes([169, 254, 77, 77])                   # a link-local address: no router is asked

TX = {"relay": programs.relay, "ethernet_tx": programs.ethernet_tx,
      "ethernet_tx_fcs": programs.ethernet_tx_fcs}
RX = {"ethernet_rx": programs.ethernet_rx, "ethernet_store_rx": programs.ethernet_store_rx}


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


def run(host, td=4, rd=6, log=print, count=None, wait=None, pulse_log2=18, store=None):
    """Answer what arrives, for ever, or until `count` answers have started.
    Board calls use the store. For compatibility, simulations supplying
    a wait callback retain the FIFO timing unless they pass store=True.
    wait: called while there is nothing to do.
    pulse_log2: see mimic.drivers.ethernet.Ethernet."""
    host.clear()                    # whatever ran before this
    if store is None:
        store = wait is None
    driver = ConcurrentEthernet if store else Ethernet
    eth = driver(host, TX, RX, td, rd, pulse_log2)
    eth.listen()
    done = 0
    while count is None or done < count:
        got = eth.poll()
        if got is None:
            if wait is not None:
                wait()
            continue
        frame, good = got
        if store:
            eth.listen()                 # before computing either checksum
        reply = answer(frame) if good else None
        if reply is not None and len(reply) <= eth.TX_MAX:
            eth.send(reply)
            if not store:
                eth.listen()
            done += 1
            log("answered", "ARP" if reply[12:14] == b"\x08\x06" else "ping", "from",
                ".".join(str(v) for v in (frame[28:32] if reply[12:14] == b"\x08\x06" else frame[26:30])))
        elif not store:
            eth.listen()
    return eth
