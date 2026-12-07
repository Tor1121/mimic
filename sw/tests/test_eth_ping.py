"""sw/board/eth_ping.py against a modelled computer on the cable: it asks
who has our address (ARP), pings, and sends things that are not for us."""
import pathlib
import struct
import sys
import zlib

SW = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SW / "board"))

import eth_ping                                              # noqa: E402
from mimic.peers_eth import Cable                            # noqa: E402
from test_ethernet_rx import RD, TD, bursts, frame_in, pair  # noqa: E402
from util import Bench                                       # noqa: E402

PC_MAC, PC_IP = bytes.fromhex("3c22fb112233"), bytes([169, 254, 77, 1])


def sum16(data):
    data += b"\x00" * (len(data) % 2)
    total = sum(struct.unpack(">%dH" % (len(data) // 2), data))
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return total ^ 0xFFFF


def arp_request(ip):
    return (b"\xff" * 6 + PC_MAC + b"\x08\x06" + b"\x00\x01\x08\x00\x06\x04\x00\x01"
            + PC_MAC + PC_IP + bytes(6) + ip + bytes(18))           # padded to 60 bytes, as a network card does


def ipv4(proto, payload, dst=eth_ping.IP, dst_mac=eth_ping.MAC, ident=7):
    head = struct.pack(">BBHHHBBH", 0x45, 0, 20 + len(payload), ident, 0x4000, 64, proto, 0) + PC_IP + dst
    head = head[:10] + struct.pack(">H", sum16(head)) + head[12:]
    frame = dst_mac + PC_MAC + b"\x08\x00" + head + payload
    return frame + bytes(max(0, 60 - len(frame)))


def echo_request(seq, size=56, **how):
    data = bytes((seq * 7 + i) & 0xFF for i in range(size))
    icmp = struct.pack(">BBHHH", 8, 0, 0, 0x1234, seq) + data
    icmp = icmp[:2] + struct.pack(">H", sum16(icmp)) + icmp[4:]
    return ipv4(1, icmp, **how)


class Computer:
    """Sends its frames one after the other, each when the cable is free
    and the one before has had time for an answer; collects what comes
    back."""

    def __init__(self, b, cable, plan):
        self.b, self.cable, self.plan = b, cable, list(plan)
        self.since, self.heard, self.rest = len(b.out), [], 0

    def tick(self):
        b = self.b
        b.run(64)
        wave = pair(b, self.since)
        found = bursts(wave)
        for start, burst in found:
            if start + len(burst) + 4 < len(wave):                  # the whole of it is in
                self.since += start + len(burst)
                raw = frame_in(burst)
                assert raw[:8] == bytes([0x55] * 7 + [0xD5])
                assert raw[-4:] == zlib.crc32(raw[8:-4]).to_bytes(4, "little"), "the chip's CRC"
                self.heard.append(raw[8:-4])
                self.rest = 0
                break
        self.rest += 1
        if self.plan and not self.cable.busy() and self.rest > 60:
            frame, how = self.plan.pop(0)
            self.cable.send(frame, gap=1000, **how)
            self.rest = 0


def session(plan, answers):
    cable = Cable(seed=4)
    b = Bench(pads=lambda: cable.sample() << RD, mid=lambda: cable.sample() << RD)
    pc = Computer(b, cable, plan)
    log = []
    eth_ping.run(b.host, TD, RD, log=lambda *a: log.append(" ".join(a)), count=answers, wait=pc.tick,
                 pulse_log2=None)                                   # no link pulses: only frames come back
    for _ in range(40):
        pc.tick()
    return pc, log


def test_the_chip_answers_arp_and_ping():
    pings = [echo_request(1), echo_request(2, size=32), echo_request(3, size=58)]
    plan = [(arp_request(eth_ping.IP), {}),
            (pings[0], {"jitter": 5, "distortion": 4}),
            (arp_request(bytes([169, 254, 77, 78])), {}),                    # who has somebody else?
            (ipv4(17, bytes(40), dst=b"\xff" * 4, dst_mac=b"\xff" * 6), {}),    # a UDP broadcast
            (pings[0], {"crc": b"\x00\x11\x22\x33"}),                        # a ping damaged on the way
            (echo_request(9, size=200), {}),                                 # a ping too long for the queue
            (echo_request(8, dst=bytes([169, 254, 77, 78])), {}),            # a ping to somebody else
            (pings[1], {}),
            (pings[2], {"bit_ns": 100.01})]
    pc, log = session(plan, answers=4)
    assert not pc.plan
    assert log == ["answered ARP from 169.254.77.1"] + ["answered ping from 169.254.77.1"] * 3
    assert len(pc.heard) == 4
    arp = pc.heard[0]
    assert arp[:6] == PC_MAC and arp[6:12] == eth_ping.MAC and arp[12:14] == b"\x08\x06"
    assert arp[14:22] == b"\x00\x01\x08\x00\x06\x04\x00\x02"                 # a reply
    assert arp[22:32] == eth_ping.MAC + eth_ping.IP and arp[32:42] == PC_MAC + PC_IP
    for request, reply in zip(pings, pc.heard[1:]):
        size = struct.unpack(">H", request[16:18])[0]
        assert reply[:6] == PC_MAC and reply[6:12] == eth_ping.MAC and reply[12:14] == b"\x08\x00"
        ip, icmp = reply[14:34], reply[34:14 + size]
        assert sum16(ip) == 0 and ip[12:16] == eth_ping.IP and ip[16:20] == PC_IP and ip[9] == 1
        assert struct.unpack(">H", ip[2:4])[0] == size
        assert icmp[0] == 0 and sum16(icmp) == 0, "an echo reply with a good checksum"
        assert icmp[4:] == request[38:14 + size], "identifier, sequence number and data come back as they went"


def test_answers_are_only_for_what_is_asked_of_us():
    ours = echo_request(1)
    assert eth_ping.answer(ours) is not None
    assert eth_ping.answer(ours[:40]) is None                                # too short to be anything
    assert eth_ping.answer(ours[:14] + b"\x46" + ours[15:]) is None          # a header length that is not the frame's
    assert eth_ping.answer(ours[:24] + b"\x00\x00" + ours[26:]) is None      # a wrong header checksum
    bad = bytearray(ours)
    bad[60] ^= 1                                                             # a wrong ICMP checksum
    assert eth_ping.answer(bytes(bad)) is None
    assert eth_ping.answer(ipv4(1, b"\x00" + ours[35:])) is None             # an echo reply is not a request
    assert eth_ping.answer(ours[:20] + b"\x20\x00" + ours[22:]) is None      # a fragment
    assert eth_ping.answer(arp_request(eth_ping.IP)[:21] + b"\x02" + arp_request(eth_ping.IP)[22:]) is None   # an ARP reply
