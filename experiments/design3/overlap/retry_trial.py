# SPDX-License-Identifier: Apache-2.0
"""One arriving report, arbitrarily many damaged USB attempts, one ACK."""
from mimic import peers_usb as usb
from reverse_trial import ReverseTrial
from traffic import PERIOD


class RetryTrial(ReverseTrial):
    def __init__(self, report, failures, *, toggle=0, format="raw", distract=False, phase=0,
                 raw=None, distractor_raw=None, wait_for_report=0):
        self.failures = tuple(failures)
        self.reply_count = 2 * (1 + len(self.failures))
        self.cycles = 5900 + 2200*len(self.failures)
        super().__init__(report, toggle=toggle, format=format, phase=phase, raw=raw,
                         wait_for_report=wait_for_report)
        if distract:
            # A good frame with different data, entirely while the
            # first report is still in flight. It must not replace it.
            assert self.failures
            other = ReverseTrial(bytes(v ^ 255 for v in report), format=format, raw=distractor_raw)
            self.events.extend((t + PERIOD*3360, v) for t, v in other.events)
            assert all(x[0] < y[0] for x, y in zip(self.events, self.events[1:]))

    def script(self, h):
        token = usb.token("IN", self.addr, self.ep)
        data = ("DATA%d" % self.toggle, self.report)
        for i, damage in enumerate(self.failures + ("ok",)):
            delay = 4350 + self.wait_for_report + 2200*i - self.offset - h.n
            assert delay > 0
            yield from h.idle((delay+3)//4)
            yield from h.send(token)
            packet = yield from h.receive()
            assert usb.unpack_data(packet) == data, (i, damage, usb.unpack_data(packet))
            self.responses.append(("data", packet))
            yield from h.idle(3)
            ack = usb.symbols(usb.handshake("ACK"))
            if damage == "missing":
                yield from h.idle(18)
            else:
                if damage == "pid":
                    ack[10] = ack[10][::-1]
                elif damage == "late_j":
                    ack.insert(-1, (0, 0))
                elif damage == "late":
                    yield from h.idle(12)
                elif damage != "ok":
                    k, replacement = damage
                    assert replacement != ack[k]
                    ack[k] = replacement
                    self.bad_symbol = damage
                yield from h._symbols(ack)
            yield from h.idle(5)
            yield from h.send(token)
            empty = yield from h.receive()
            assert empty == usb.handshake("NAK")
            self.responses.append(("nak", empty))
        yield from h.idle(8)

    def check_wire(self):
        result = super().check_wire()
        # After excluding launch offsets all copies have identical
        # differential levels and enables. A single late bit fails.
        captures = [self.wire[a:b] for a, b in result["USB_enable"][::2]]
        assert len(captures) == len(self.failures) + 1
        assert all(w == captures[0] for w in captures)
        result["attempts"] = len(captures)
        return result
