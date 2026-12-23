# SPDX-License-Identifier: Apache-2.0
"""Run with the board interpreter and the generated image on its search path."""
import binascii
import sys

import image
from mimic import regs
from mimic.drivers import e2_command
from mimic.host import Host
from mimic.spi import SpiBus


class Port:
    def __init__(self, source):
        self.source = source
        self.count = self.size = 0

    def exchange(self, tx):
        word = self.source.read(5)
        assert len(word) == 5 and tx[0] == word[0]
        n = 2 if word[0] & 127 == regs.IMEM_DATA else 4
        assert len(tx) == n+1 and not any(word[n+1:])
        self.count += 1
        self.size += n+1
        if tx[0] & 128:
            assert tx == word[:n+1]
            return bytes(n+1)
        assert not any(tx[1:])
        return b"\0" + word[1:n+1]


with open(sys.argv[1], "rb") as stream:
    port = Port(stream)
    host = Host(SpiBus(port.exchange))
    e2_command.arm(host, image)
    tracking = sys.argv[3:] == ["tracking"]
    assert hasattr(image, "strobe") == tracking
    assert port.count == (216 if tracking else 196)
    frame = e2_command.accepted_frame(host)
    if sys.argv[2] == "clean":
        assert host.tx_level(3) == host.rx_level(2) == 0
    assert not stream.read(1)
    print(port.count, port.size, binascii.hexlify(frame).decode() if frame else "none")
