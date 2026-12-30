"""sw/board/eth_ping48.py: ping at a 48 MHz clock, against a modelled computer on the cable."""
import zlib

import pytest

from mimic.asm import assemble
from mimic.peers_eth import Cable
from test_eth_ping import PC_IP, SW, arp_request, echo_request, eth_ping, ipv4
from test_ethernet_rx import RD, TD, bursts, pair
from util import Bench

import eth48_programs
import eth_ping48

STARTS = (0, 2, 5, 7, 10)                # five half bits in twelve clocks


def frame_in48(burst):
    """The bytes of a frame, read as a receiver would: the middle of each half bit."""
    first = next(i for i, level in enumerate(burst) if level[0] != level[1])
    halves = []
    for k in range(2 * len(burst)):
        at = first + 12 * (k // 5) + STARTS[k % 5]
        if at + 1 >= len(burst) or burst[at] != burst[at + 1] or burst[at][0] == burst[at][1]:
            break
        halves.append(burst[at][0])
    bits = []
    for a, b in zip(halves[::2], halves[1::2]):
        if a == b:
            break                        # the end mark: high for three bit times
        bits.append(b)
    assert len(bits) % 8 == 0
    return bytes(sum(v << k for k, v in enumerate(bits[j:j + 8])) for j in range(0, len(bits), 8))


class Computer:
    """Asks, listens, and asks the next thing when the answer has been heard or is overdue."""

    def __init__(self, b, cable, plan, pause):
        self.b, self.cable, self.plan, self.pause = b, cable, list(plan), pause
        self.since, self.heard, self.quiet, self.asked, self.sent = len(b.out), [], 0, [], []

    def tick(self):
        self.b.run(64)
        wave = pair(self.b, self.since)
        for start, burst in bursts(wave):
            if start + len(burst) + 4 < len(wave):
                self.sent.append((self.since + start, self.since + start + len(burst)))
                self.since += start + len(burst)
                raw = frame_in48(burst)
                assert raw[:8] == b"\x55" * 7 + b"\xd5"
                assert raw[-4:] == zlib.crc32(raw[8:-4]).to_bytes(4, "little")
                self.heard.append(raw[8:-4])
                break
        self.quiet += 1
        if self.plan and not self.cable.busy() and self.quiet > self.pause:
            frame, how = self.plan.pop(0)
            self.cable.send(frame, gap=9600, **how)
            self.quiet = 0
            self.asked.append(len(self.b.out))


def session(plan, answers, pause=90, seed=4):
    cable = Cable(sample_ns=1000 / 96, seed=seed)
    b = Bench(pads=lambda: cable.sample() << RD, mid=lambda: cable.sample() << RD)
    pc, log = Computer(b, cable, plan, pause), []
    eth_ping48.run(b.host, TD, RD, log=lambda *a: log.append(" ".join(a)), count=answers, wait=pc.tick,
                   link_pulses=0)
    for _ in range(120):
        pc.tick()
    assert not pc.plan
    return pc, log


def test_the_programs_are_the_assembled_source():
    for name, program in assemble((SW / "board/eth_ping48.pio").read_text()).items():
        assert getattr(eth48_programs, name).instructions == program.instructions
        assert getattr(eth48_programs, name).public == program.public


@pytest.mark.parametrize("ppm", [-100, 0, 100])
def test_answers_arp_and_pings_and_nothing_else(ppm):
    ok = {"bit_ns": 100 * (1 + ppm / 1e6), "jitter": 4}
    pings = [echo_request(i, size=size) for i, size in enumerate((56, 32, 58, 56), 1)]
    plan = [(arp_request(eth_ping.IP), ok), (pings[0], ok),
            (arp_request(bytes([169, 254, 77, 78])), ok),               # who has somebody else?
            (ipv4(17, bytes(40), dst=b"\xff" * 4, dst_mac=b"\xff" * 6), ok),
            (pings[0], dict(ok, crc=b"\x00\x11\x22\x33")),              # damaged on the way
            (echo_request(9, size=200), ok),                            # its reply does not fit
            (pings[1], ok), (pings[2], ok), (pings[3], ok)]
    pc, log = session(plan, answers=5)
    who = ".".join(map(str, PC_IP))
    assert log == ["listening at 48 MHz", "answered ARP from " + who] + ["answered ping from " + who] * 4
    assert pc.heard == [eth_ping.answer(f).ljust(60, b"\0") for f in [arp_request(eth_ping.IP)] + pings]


def test_a_question_that_comes_during_the_reply():
    """The second ping starts while the first answer is still on the wire."""
    pings = [echo_request(i) for i in range(1, 5)]
    pc, _ = session([(p, {"jitter": 3}) for p in pings], answers=4, pause=25)
    assert pc.heard == [eth_ping.answer(p) for p in pings]
    assert any(start < asked < end for asked in pc.asked for start, end in pc.sent)


def test_link_pulses_and_an_answer_between_them():
    """TD+ is high for one bit time now and then, or the computer calls the cable dead."""
    b = Bench()
    port = eth_ping48.Port(b.host, TD, RD, link_pulses=5000)
    pulse = eth48_programs.paced.public["pulse"]
    b.run(2 * 12000 + 4000)                              # 5,000 ticks of 2.4 clocks
    found = bursts(pair(b))
    assert len(found) == 2 and pulse == 12
    assert found[1][0] - found[0][0] == pytest.approx(12000, abs=40)
    for _, burst in found:
        assert burst.count((1, 0)) in (4, 5) and set(burst) <= {(1, 0), (0, 0)}
    port.send(eth_ping.answer(echo_request(1)))
    b.run(6000)
    assert frame_in48(bursts(pair(b))[2][1])[8:-4] == eth_ping.answer(echo_request(1))
