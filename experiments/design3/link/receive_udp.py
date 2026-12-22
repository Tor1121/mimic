# SPDX-License-Identifier: Apache-2.0
"""An Ethernet frame in the report format to a USB interrupt IN endpoint."""
from pathlib import Path

from live48 import PID, SYNC
from mimic.asm import assemble
from reverse import PROGS, Reverse


def receiver(format="udp"):
    if format not in ("udp", "udp_repeat"):
        raise ValueError("expected udp or udp_repeat")
    source = Path(__file__).with_name("take_udp.pio").read_text()
    if format == "udp_repeat":
        source = source.replace("set y, 11", "set y, 13")
    p = assemble(source)["take_udp"]
    if len(p.instructions) != 32:
        raise ValueError("expected exactly one page")
    return p


class ReceiveUDP(Reverse):
    """FCS and length checked. No address, IP, UDP or complement check."""

    def __init__(self, host, address=44, endpoint=1, toggle=0, format="udp"):
        if toggle not in (0, 1):
            raise ValueError("expected DATA0 or DATA1")
        pages = {1: PROGS["pack8"], 2: PROGS["listen_ack"]}
        header = SYNC | PID["DATA%d" % toggle] << 8
        self.install(host, address, endpoint, receiver(format), pages, header=header)
