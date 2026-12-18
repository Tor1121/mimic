"""Characterise the missing second echo in the Linux check, without a TAP.

Keep the real line, pads and board loop. Replace the kernel with a schedule
in 40 MHz clocks. Only the time at which request 2 is ready changes.
"""
import pathlib
import sys

import pytest

from mimic.peers_eth import Cable
from test_eth_ping import PC_MAC, arp_request, echo_request, eth_ping, sum16
from test_ethernet_rx import RD, TD
from util import Bench

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "verif/linux"))
from tap_ping import Finished, Line  # noqa: E402


def solicitation():
    """IPv6 duplicate address detection, from :: to the solicited-node group."""
    target = bytes.fromhex("fe800000000000003e22fbfffe112233")
    dst = bytes.fromhex("ff0200000000000000000001ff112233")
    ns = bytes.fromhex("8700000000000000") + target
    check = sum16(bytes(16) + dst + bytes.fromhex("000000180000003a") + ns)
    return (bytes.fromhex("3333ff112233") + PC_MAC + bytes.fromhex("86dd6000000000183aff")
            + bytes(16) + dst + ns[:2] + check.to_bytes(2, "big") + ns[4:])


@pytest.mark.parametrize("ready, outcome", [(16000, "parked"), (19712, "crc busy"), (19776, "clear")])
def test_second_reply(monkeypatch, ready, outcome):
    noise = solicitation()
    arp = arp_request(eth_ping.IP)
    one, two, three, four, five = [echo_request(i) for i in range(1, 6)]
    # Two IPv6 frames ahead of ARP delay ping 1. Give the other three
    # pings room even on the run that sends an extra reply.
    plan = ([(1024, noise), (1024, noise), (1024, arp), (ready, two)]
            + [(30000, noise), (30000, noise), (30000, three)]
            + [(46080, noise), (46080, noise), (46080, four)]
            + [(63040, noise), (63040, five)])

    class Peer:
        def read(self):
            if plan and plan[0][0] <= line.clocks:
                return plan.pop(0)[1]

        def write(self, frame):
            if frame[12:14] == b"\x08\x06":  # release the first ping on ARP resolution
                plan.insert(0, (0, one))

    # Observe what reached the host without adding a single bus read.
    received = []
    poll = eth_ping.Ethernet.poll

    def record_poll(eth):
        got = poll(eth)
        if got is not None:
            received.append(got)
        return got

    monkeypatch.setattr(eth_ping.Ethernet, "poll", record_poll)
    cable = Cable(seed=4)
    line = Line(Peer(), cable, lambda: line.clocks >= 75000)
    starts, lost = [], []

    def pads():
        model = line.b.model
        if "start" in model.mrx_did:
            starts.append((model.cycle, model.sm[0].pc, model.crc_owner if model.crc_en else None))
        if "bit lost" in model.mrx_did:
            lost.append(model.cycle)
        return line.pads()

    b = line.b = Bench(pads=pads, mid=lambda: cable.sample() << RD)
    log = []
    with pytest.raises(Finished):
        eth_ping.run(b.host, TD, RD, wait=line.step, log=lambda *words: log.append(words[1]))

    sent = [noise, noise, arp, one, two, noise, noise, three, noise, noise, four, noise, five]
    assert not plan and not line.waiting and not cable.busy()
    assert line.to_chip == sent
    assert len(starts) == len(received) == len(sent)
    second = sent.index(two)
    for i, frame in enumerate(sent):
        if i != second:
            assert received[i] == (frame, True)

    start, pc, owner = starts[second]
    frame, good = received[second]
    if outcome == "parked":
        assert pc in (0, 1) and owner == 3
        assert lost and start < min(lost) <= max(lost) < starts[second + 1][0]
        assert not good and len(frame) < len(two)
    else:
        assert not lost
        assert owner == (3 if outcome == "crc busy" else None)
        assert frame == two and good == (outcome == "clear")

    # Line decodes the transmit pads and checks preamble and FCS before write().
    expected = [1, 2, 3, 4, 5] if outcome == "clear" else [1, 3, 4, 5]
    assert log == ["ARP"] + ["ping"] * len(expected)
    arp_reply, *replies = line.from_chip
    assert arp_reply == eth_ping.answer(arp).ljust(60, b"\0")
    answered = [int.from_bytes(f[40:42], "big") for f in replies]
    print(f"Echo 2 at clock {start}, RX PC {pc}, CRC owner {owner}, {len(lost)} bits lost, "
          f"poll returned {len(frame)} bytes, good={good}, answered {answered}")
    assert answered == expected
    assert all(f[34] == 0 and sum16(f[14:34]) == sum16(f[34:]) == 0 for f in replies)
