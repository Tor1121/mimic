# SPDX-License-Identifier: Apache-2.0
"""Unassisted Ethernet reports, including retransmission after a missed ACK."""
from copy import deepcopy
from pathlib import Path

from mimic import isa, regs
from mimic.asm import assemble
from reverse import Wiring
from reverse_stream import MORE, programs


EXTRA = assemble(Path(__file__).with_suffix(".pio").read_text())


def images(format="raw"):
    pages = programs(format)
    pages[1] = EXTRA["remember"]
    pages[6] = deepcopy(pages[1])
    for label, value in [("pid_lo", 23), ("pid_hi", 4)]:
        pages[6].instructions[pages[6].public[label]] = isa.encode_set(isa.SET_X, value)
    pages[4] = EXTRA["decide"]
    pages[7] = EXTRA["finish"]
    pages[8] = EXTRA["route"]
    assert pages[8].public == {"accepted": 16, "retry": 24}
    return pages


class Retrying(Wiring):
    """Load once on a fresh chip, with DATA0 expected. One report in flight.

    A new Ethernet frame can arrive after ACK and the two return
    page swaps. Earlier frames pass by. A damaged, late or absent
    ACK causes a fresh conversion of the saved bytes. Polls during
    conversion get NAK. There is no timer that throws a report away.
    """
    def __init__(self, host, address=44, endpoint=1, format="raw"):
        pages = images(format)
        self.install(host, address, endpoint, pages[0], pages, sender=MORE["gated"])

    def status(self):
        flags = self.host.bus.read(regs.IRQ)
        return {
            "pending": bool(flags & 64),
            "data1": bool(flags & 2),
            "bad_frame_seen": bool(flags & 128),
            "retry": bool(flags & 16),
        }
