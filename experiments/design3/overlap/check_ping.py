# SPDX-License-Identifier: Apache-2.0
"""Prove the plain-Python peers feed the same bytes as the original tests."""
from test_eth_ping import echo_request, eth_ping, sum16
from wire_ipv4 import echo


def test_all_ping_lengths():
    for length in range(60, 1515):
        request = echo(12, length)
        reply = echo(11, length, reply=True)
        assert request == echo_request(12, size=length-42)
        assert reply == eth_ping.answer(echo_request(11, size=length-42))
        for packet in (request, reply):
            assert len(packet) == length
            assert sum16(packet[14:34]) == sum16(packet[34:]) == 0
