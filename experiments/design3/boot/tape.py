# SPDX-License-Identifier: Apache-2.0
from struct import pack

from mimic.store import MimicStore


class Tape(MimicStore):
    """Record only bus transactions, pin samples and observable answers."""
    def __init__(self):
        super().__init__()
        self.raw = bytearray()

    def step(self, pads_in=0, bus=None, mid=None):
        answer = super().step(pads_in, bus, mid)
        flags, address, data = int(mid is not None), 0, 0
        if bus:
            address = bus[1]
            if bus[0] == "w":
                flags |= 2
                data = bus[2]
            else:
                flags |= 4
                if answer is not None:
                    flags |= 8
                    data = answer
        self.raw.extend(pack("<HHBBIHBxxx", pads_in, mid or 0, flags, address, data & 0xFFFFFFFF,
                             self.pads_out, self.pads_oe))
        return answer
