# SPDX-License-Identifier: Apache-2.0
"""Reproduce a possible burst on the 40 MHz TAP bench without a network interface."""
from inspect import signature
from pathlib import Path
import struct

import pytest

import tap_ping as tap
from mimic import model
from test_eth_ping import PC_MAC, arp_request, echo_request, sum16


def solicitation():
    # A valid ICMPv6 router solicitation from :: to ff02::2, without options.
    dst = bytes.fromhex("ff020000000000000000000000000002")
    prefix = bytes(16) + dst + struct.pack(">II", 8, 58)
    raw = bytes.fromhex("8500000000000000")
    packet = raw[:2] + struct.pack(">H", sum16(prefix + raw)) + raw[4:]
    assert sum16(prefix + packet) == 0
    return (bytes.fromhex("333300000002") + PC_MAC + bytes.fromhex("86dd6000000000083aff")
            + bytes(16) + dst + packet)


MODES = [False, True] if "store" in signature(tap.eth_ping.run).parameters else [False]


@pytest.mark.parametrize("store", MODES, ids=lambda s: "store" if s else "fifo")
@pytest.mark.parametrize("offset", [0, 7680], ids=["queued", "delayed"])
def test_second_echo(store, offset):
    for module in (tap.eth_ping, model):
        assert Path(module.__file__).resolve().is_relative_to(tap.ROOT)
    ipv6 = solicitation()
    arp = arp_request(tap.eth_ping.IP)
    echo = {i: echo_request(i) for i in range(1, 6)}
    assert len(ipv6) == 62 and len(echo[1]) == 98 and tap.eth_ping.answer(ipv6) is None
    plan, seen, launched, replies, logged = [], [], [], [], []
    origin = None

    def done():
        if origin is None and not seen:
            plan.extend([(0, ipv6), (0, ipv6), (0, arp)])
        assert line.clocks <= 80000
        return origin is not None and line.clocks >= origin + 56576

    class Peer:
        def read(self):
            if plan and plan[0][0] <= line.clocks:
                frame = plan.pop(0)[1]
                seen.append(frame)
                return frame
            return None

        def write(self, frame):
            nonlocal origin
            if frame[12:14] == b"\x08\x06":
                assert origin is None and frame == tap.eth_ping.answer(arp).ljust(60, b"\0")
                origin = line.clocks
                # Only the second echo's release differs between the two trials.
                for t, f in [(0, echo[1]), (offset, echo[2]), (15744, ipv6), (19008, ipv6),
                             (22656, echo[3]), (30656, ipv6), (33728, ipv6), (36736, echo[4]),
                             (44928, ipv6), (48128, echo[5])]:
                    plan.append((origin+t, f))
            else:
                seq = int.from_bytes(frame[40:42], "big")
                assert frame == tap.eth_ping.answer(echo[seq])
                assert sum16(frame[14:34]) == sum16(frame[34:]) == 0
                replies.append((seq, line.clocks-origin))

    def observe(what, frame):
        if what == "on the line to the chip" and frame[12:14] == b"\x08\x00":
            # Line.service sends only when free. Cable.send adds 9,600 ns at 40 MHz.
            assert not cable.busy()
            launched.append((int.from_bytes(frame[40:42], "big"), line.clocks-origin+384))

    cable = tap.Cable(seed=4)
    line = tap.Line(Peer(), cable, done)
    line.note = observe
    b = line.b = tap.Bench(pads=line.pads, mid=lambda: cable.sample() << tap.RD)
    line.since = len(b.out)
    with pytest.raises(tap.Finished):
        tap.eth_ping.run(b.host, tap.TD, tap.RD, log=lambda *args: logged.append(line.clocks),
                         wait=line.step, **({"store": True} if store else {}))
    assert not plan and not line.waiting and line.to_chip == seen and seen.count(ipv6) == 7
    assert len(seen) == 13 and [seq for seq, _ in launched] == [1, 2, 3, 4, 5]
    assert len(logged) == len(line.from_chip) == 1 + len(replies)
    # At 10 Mbit/s one octet is 32 clocks. The end symbol takes 12 more.
    idle = launched[1][1] - launched[0][1] - ((98+8+4)*32+12)
    assert idle == (4148 if offset else 436)
    assert [seq for seq, _ in replies] == ([1, 2, 3, 4, 5] if store or offset else [1, 3, 4, 5])
    print("store", store, "offset", offset, "ARP", origin, "RX1,2 begins", launched[:2],
          "idle gap", idle, "reply1 logged", logged[1]-origin, "replies", replies,
          "clocks", b.model.cycle)
