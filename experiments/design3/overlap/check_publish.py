# SPDX-License-Identifier: Apache-2.0
"""Move the USB responder's actual MOV STATUS across the publish clock."""
from filtered import Filtered
from mimic import peers_usb as usb, regs
from reverse_bench import Bench
from reverse_stream import MORE
from reverse_trial import ReverseTrial


class EdgePoll(ReverseTrial):
    def script(self, h):
        token = usb.token("IN", self.addr, self.ep)

        def poll():
            yield from h.send(token)
            packet = yield from h.receive()
            if packet == usb.handshake("NAK"):
                self.responses.append(("nak", packet))
                return False
            assert usb.unpack_data(packet) == ("DATA0", self.report)
            self.responses.append(("data", packet))
            return True

        yield from h.idle(4)
        early = yield from poll()
        self.reply_count = 2 if early else 3
        if not early:
            yield from h.idle(8)
            assert (yield from poll())
        yield from h.idle(3)
        yield from h.send(usb.handshake("ACK"))
        yield from h.idle(4)
        assert not (yield from poll())
        yield from h.idle(6)


def arrive(start):
    bench = Bench(Filtered, capture=True)
    peer = EdgePoll(format="udp_repeat")
    peer.offset = start
    bench.run(peer)
    record = peer.check_wire()
    # IRQ is sampled at the start of each cycle, PC at its end.
    pc = MORE["gated"].public["quiet"] + 1
    decisions = [n for n in range(peer.cycles) if bench.sim.pc[bench.start+n-1][2] == pc]
    expected = ["data" if bench.flags[n] & 64 else "nak" for n in decisions]
    assert record["USB_replies"] == expected and expected.count("data") == 1
    assert bench.finish().status() == dict(pending=False, data1=True,
                                           bad_frame_seen=False, retry=False)
    assert not bench.sim.bus.read(regs.FDEBUG) & 0x0fff0fff
    [(published, pid, retry)] = bench.published
    assert pid == 0 and not retry
    return decisions[0] - published, expected[0]


def test_publication_boundary():
    # Calibrate with a late enough poll. Vary only the peer launch.
    late = 4200
    difference, packet = arrive(late)
    assert difference > 0 and packet == "data"
    for delta in range(-5, 6):
        actual = arrive(late - difference + delta)
        assert actual == (delta, "nak" if delta < 0 else "data")
