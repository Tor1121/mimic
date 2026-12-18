"""One store reception can overlap an Ethernet reply on the unchanged chip."""
import zlib

import pytest

from mimic.drivers.ethernet import ConcurrentEthernet
from mimic.host import Host
from mimic.peers_eth import Cable
from test_eth_ping import arp_request, echo_request, eth_ping, sum16
from test_ethernet_rx import RD, TD, bursts, frame_in, pair
from test_ping_second_reply import Finished, Line, solicitation
from util import Bench


def check_reply(raw, request):
    assert raw[:8] == b"\x55" * 7 + b"\xd5"
    frame = raw[8:-4]
    assert raw[-4:] == zlib.crc32(frame).to_bytes(4, "little")
    assert frame == eth_ping.answer(request).ljust(60, b"\x00")
    if request[12:14] == b"\x08\x00":
        assert frame[34] == 0 and frame[38:] == request[38:]
        assert sum16(frame[14:34]) == sum16(frame[34:]) == 0


@pytest.mark.parametrize("ready", [16000, 19712, 19776])
def test_store_second_reply(ready):
    """The same releases as test_ping_second_reply, including waiting for ARP."""
    noise = solicitation()
    arp = arp_request(eth_ping.IP)
    one, two, three, four, five = [echo_request(i) for i in range(1, 6)]
    plan = [(1024, noise), (1024, noise), (1024, arp), (ready, two),
            (30000, noise), (30000, noise), (30000, three),
            (46080, noise), (46080, noise), (46080, four),
            (63040, noise), (63040, five)]

    class Peer:
        def read(self):
            if plan and plan[0][0] <= line.clocks:
                return plan.pop(0)[1]

        def write(self, frame):
            if frame[12:14] == b"\x08\x06":
                plan.insert(0, (0, one))

    cable = Cable(seed=4)
    line = Line(Peer(), cable, lambda: line.clocks >= 75000)
    starts = []

    def pads():
        model = line.b.model
        if "start" in model.mrx_did:
            starts.append(model.cycle)
        assert "bit lost" not in model.mrx_did
        assert not model.crc_en or model.crc_owner == 0
        return line.pads()

    b = line.b = Bench(pads=pads, mid=lambda: cable.sample() << RD)
    with pytest.raises(Finished):
        eth_ping.run(b.host, TD, RD, wait=line.step, store=True)
    assert not plan and not line.waiting and not cable.busy()
    assert line.to_chip == [noise, noise, arp, one, two, noise, noise, three, noise, noise, four, noise, five]
    assert len(starts) == len(line.to_chip)
    assert [int.from_bytes(f[40:42], "big") for f in line.from_chip[1:]] == [1, 2, 3, 4, 5]
    sent = bursts(pair(b))
    assert len(sent) == 6
    start, reply = sent[1]
    assert start < starts[4] < start + len(reply)
    for (_, burst), request in zip(sent, [arp, one, two, three, four, five]):
        check_reply(frame_in(burst), request)


def answering():
    """Use the plain board Host and the default board call. Stop just after GO."""
    cable = Cable(seed=4)
    b = Bench(pads=lambda: cable.sample() << RD, mid=lambda: cable.sample() << RD)
    eth = eth_ping.run(Host(b.bus), TD, RD, count=0)
    assert isinstance(eth, ConcurrentEthernet) and eth.listening
    one = echo_request(1)
    cable.send(one)
    b.run(4300)   # leave the full interframe gap even for delay=0
    assert eth.poll() == (one, True)
    eth.listen()
    eth.send(eth_ping.answer(one))
    return b, cable, eth


@pytest.mark.parametrize("delay", range(0, 3585, 64))
def test_during_reply(delay):
    """Move request 2's preamble across reply 1 in 1.6 us steps."""
    b, cable, eth = answering()
    go = len(b.out)
    two = echo_request(2)
    cable.send(two, gap=delay * 25)
    b.run(delay + 3600)
    assert eth.poll() == (two, True)
    eth.listen()
    eth.send(eth_ping.answer(two))
    b.run(4200)
    (start, first), (next_start, second) = bursts(pair(b))
    assert go < start < go + 64 and start + len(first) < go + 3584
    assert next_start - (start + len(first)) >= 384
    check_reply(frame_in(first), echo_request(1))
    check_reply(frame_in(second), two)


@pytest.mark.parametrize("read_early", [False, True])
def test_third_request_while_second_unread(read_early):
    b, cable, eth = answering()
    two, three, four = [echo_request(i) for i in (2, 3, 4)]
    cable.send(two, gap=5000)
    cable.send(three, gap=9300)     # 9.6 us after FCS, including 300 ns end pulse
    # Identical inputs. Read either in the gap or after both frames.
    b.run(3800 if read_early else 8000)
    assert eth.poll() == (two, True)
    eth.listen()
    eth.send(eth_ping.answer(two))
    b.run(4200)
    assert not cable.busy()
    if read_early:
        assert eth.poll() == (three, True)
        eth.listen()
        eth.send(eth_ping.answer(three))
    else:
        assert eth.poll() is None
    cable.send(four)
    b.run(4200)
    assert eth.poll() == (four, True)
    eth.listen()
    eth.send(eth_ping.answer(four))
    b.run(4200)
    sent = bursts(pair(b))
    expected = [echo_request(1), two] + ([three] if read_early else []) + [four]
    assert len(sent) == len(expected)
    for (_, burst), request in zip(sent, expected):
        check_reply(frame_in(burst), request)


def test_ping_limits_and_bad_crc():
    b, cable, eth = answering()
    bad = echo_request(2)
    cable.send(bad, crc=bytes(4))
    b.run(4300)
    assert eth.poll() == (bad, False)
    eth.listen()
    request = echo_request(3, size=58)
    cable.send(request)
    b.run(4300)
    assert eth.poll() == (request, True)
    eth.listen()
    with pytest.raises(ValueError):
        eth.send(request + b"x")
    eth.send(eth_ping.answer(request))
    b.run(4200)
    check_reply(frame_in(bursts(pair(b))[1][1]), request)


def test_board_spi_and_first_request_after_arp():
    """Default board entry, plain Host over SPI, ping ready on the ARP reply."""
    arp, one = arp_request(eth_ping.IP), echo_request(1)
    pending = [arp]

    class Peer:
        def read(self):
            if pending and line.clocks >= 100000:     # allow SPI setup
                return pending.pop()

        def write(self, frame):
            if frame[12:14] == b"\x08\x06":
                pending.append(one)

    cable = Cable(seed=4)
    line = Line(Peer(), cable, lambda: False)

    def pads():
        assert line.clocks < 250000, "timed out waiting for both answers"
        return line.pads()

    b = line.b = Bench(pads=pads, mid=lambda: cable.sample() << RD, spi=True, clk_per_bit=8)
    eth_ping.run(Host(b.bus), TD, RD, count=2)
    b.run(4200)
    assert line.to_chip == [arp, one]
    assert len(line.from_chip) == 2
    (_, first), (_, second) = bursts(pair(b))
    check_reply(frame_in(first), arp)
    check_reply(frame_in(second), one)
