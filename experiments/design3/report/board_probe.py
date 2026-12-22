# SPDX-License-Identifier: Apache-2.0
"""MicroPython smoke test run by check_board.py with a recorded SPI peer."""
import sys

from mimic.spi import SpiBus
from load_report import load_after_reset, IDLE


class Peer:
    """Match the complete SPI exchange, including the address and byte count."""
    def __init__(self, expected):
        self.expected = expected

    def exchange(self, tx):
        n = self.expected.read(1)[0]
        assert tx == self.expected.read(n)
        rx = self.expected.read(n)
        assert len(rx) == n
        return rx

    def idle(self, clocks):
        assert self.expected.read(1)[0] == IDLE
        assert clocks == int.from_bytes(self.expected.read(4), "little")


with open(sys.argv[2], "rb") as expected:
    peer = Peer(expected)
    bus = SpiBus(peer.exchange, peer.idle)
    mode = load_after_reset(bus, sys.argv[1])
    assert not expected.read(1)
print("matched", mode)
