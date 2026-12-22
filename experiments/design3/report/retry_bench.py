# SPDX-License-Identifier: Apache-2.0
"""Full-speed endpoint that misses one ACK and sends the same DATA0 again."""
from hashlib import sha256

from bench import Probe

WINDOW = 4608
FRAMES = (2047, 0, 1)
FIRST = bytes.fromhex("7fc3ff018000a601")
NEXT = bytes.fromhex("de7362cb0019bb01")


class RetryingEndpoint:
    def __init__(self, overlap=True, first_frame=FRAMES[0]):
        self.overlap = overlap
        self.frames = [(first_frame + i) % 2048 for i in range(len(FRAMES))]
        self.rows = []
        self.now = 0
        self.line = None
        self.digest = sha256()

    def sample(self, oe, out):
        i = len(self.rows)
        if self.line is None and oe:
            assert oe == 12 and i < len(FRAMES)
            if i:
                assert self.now == self.rows[-1]["sof_enable"] + 48_000
            self.start = self.now
            self.data = (FIRST, FIRST, NEXT)[i]
            self.line = Probe(self.data, repeat=True, frame_number=self.frames[i], gap=(8, 66, 19)[i],
                              pid="DATA0" if i < 2 else "DATA1")
        pins = 8
        if self.line:
            line = self.line
            pins = line.sample(oe, out) & ~1
            if line.time == WINDOW:
                assert line.check(self.data, duplicate=i == 1)
                assert line.ack_gap == (19 if self.overlap and i != 1 else 18)
                t = self.start
                row = dict(frame=self.frames[i], pid="DATA0" if i < 2 else "DATA1", report=self.data.hex(),
                           duplicate=i == 1, sof_enable=t, sof_K=t + 2, sof_release=t + line.sof_end,
                           in_enable=t + line.token_start, in_K=t + line.token_start + 2,
                           in_release=t + line.token_start + len(line.token),
                           data_K=t + line.start, data_release=t + line.start + len(line.answer),
                           ack_gap=line.ack_gap, ack_K=t + line.ack_start, usb_release=t + line.usb_end)
                if i != 1:
                    row.update(ethernet_enable=t + line.ether_start, ethernet_release=t + line.ether_end,
                               ethernet_hex=line.raw[8:].hex())
                    if self.overlap:
                        assert 62 <= line.usb_end - line.ether_start <= 65
                        row.update(both_enabled=[t + line.ether_start, t + line.usb_end])
                    else:
                        assert line.ether_start > line.usb_end
                self.rows.append(row)
                self.line = None
        self.digest.update(bytes((pins, oe, out & 255)))
        self.now += 1
        return pins
