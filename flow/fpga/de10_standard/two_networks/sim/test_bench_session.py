# SPDX-License-Identifier: Apache-2.0
"""The whole bench session on the model: pico/two_networks.py as it is, with
a simulated laptop on both cables. Run with `-p recorder` to compare every
clock with the E1 Verilog."""
import two_networks
from laptop import Laptop, chatter, sof, udp
from mimic import peers_usb as usb
from mimic.host import Host
from mimic.sim import Sim

ADDRESS = 24
ACK, NAK = usb.handshake("ACK"), usb.handshake("NAK")


class Paced:
    """The host's bus with a pause after every access, as SPI has."""
    def __init__(self, bus, pause=24):
        self.bus, self.pause, self.count = bus, pause, 0

    def write(self, a, v):
        self.count += 1
        self.bus.write(a, v)
        self.bus.idle(self.pause)

    def read(self, a):
        self.count += 1
        v = self.bus.read(a)
        self.bus.idle(self.pause)
        return v

    def idle(self, n=1):
        self.bus.idle(n)


def windows(h, record):
    """The order of requests in witness/2026-12-13-usb-pico.txt, with the two
    questions Windows adds for a device it has not met."""
    yield from h.reset(400)
    yield from h.idle(400)
    record.append((yield from usb.control(h, 0, usb.get_descriptor(1, 0, 64), give_up_after=1)))
    yield from h.reset(400)
    yield from h.idle(400)
    assert (yield from usb.control(h, 0, [0, 5, ADDRESS, 0, 0, 0, 0, 0])) == b""
    yield from h.idle(400)
    for kind, index, length in ((1, 0, 18), (2, 0, 255), (3, 0, 255), (3, 2, 255), (1, 0, 18), (2, 0, 9), (2, 0, 25)):
        record.append((yield from usb.control(h, ADDRESS, usb.get_descriptor(kind, index, length))))
    yield from usb.ms_os_queries(record, ADDRESS)(h)
    record.append((yield from usb.control(h, ADDRESS, [0x80, 0, 0, 0, 0, 0, 2, 0])))
    record.append((yield from usb.control(h, ADDRESS, [0, 9, 1, 0, 0, 0, 0, 0])))
    record.append((yield from usb.control(h, ADDRESS, usb.get_descriptor(3, 1, 255))))


class Session:
    def __init__(self, messages, lose_ack=(), noise=True):
        self.messages, self.lose_ack, self.noise = messages, lose_ack, noise
        self.phase, self.lines, self.record = "learn", [], []
        self.got, self.repeats, self.naks, self.missed, self.again = [], 0, 0, 0, []
        self.laptop = Laptop(self.script)

    def log(self, *words):
        line = " ".join(str(w) for w in words)
        self.lines.append(line)
        if line == "plug in the USB plug now":
            self.phase = "plug"

    def script(self, pc, h):
        while "waiting for a packet" not in "".join(self.lines):
            yield from h.idle(8)
        yield from h.idle(4000)                             # the capture programs are in by then
        for body in chatter()[:3]:
            pc.say(body, 2000)
            yield from h.idle(3000)
        greeting = 0x0102
        while self.phase == "learn":                        # as the laptop's program: until somebody is there
            pc.say(udp(b"\0hello  ", greeting), 2000, damage=greeting == 0x0102)
            greeting += 1
            for _ in range(500):
                if self.phase == "learn":
                    yield from h.idle(8)
        yield from windows(h, self.record)
        assert (yield from usb.control(h, ADDRESS, [0x40, 3, 0, 0, 0, 0, 0, 0])) == b""
        number = 2040
        while self.phase != "alone":                        # the Pico loads: nothing but the frame marks
            yield from h.idle(700)
            yield from h.send(sof(number))
            number += 1
        toggle = 0
        for k, message in enumerate(self.messages):
            if self.noise:
                pc.say(chatter(k)[k % 9], 100)
                if k % 4 == 1:
                    pc.say(udp(b"DAMAGED!", 4), 100, damage=True)
            # Apart from that the pause every sender leaves, and no more, lies between two frames.
            end = pc.say(udp(message, (0xFFF0 + 5 * k) & 0xFFFF), (0, 9000)[k & 1])
            losses = 2 if k in self.lose_ack else 0
            for _ in range(400):
                yield from h.idle(300)
                yield from h.send(sof(number))
                number += 1
                yield from h.idle(20)
                yield from h.send(usb.token("IN", ADDRESS, 1))
                answer = yield from h.receive()
                if answer is None:
                    self.missed += 1
                    continue
                if answer == NAK:
                    self.naks += 1
                    if pc.n > end + 8000:                   # as the laptop's program does after a quarter second
                        self.again.append(k)
                        end = pc.say(udp(message, (0xFFF1 + 5 * k) & 0xFFFF))
                    continue
                name, data = usb.unpack_data(answer)
                assert name == "DATA%d" % toggle, "message %d as %s" % (k, name)
                assert pc.n > end
                assert data == message, (k, data, message)
                if losses:
                    losses -= 1
                    self.repeats += 1
                    yield from h.idle(20)                   # the acknowledgement is lost
                    continue
                yield from h.idle(3)
                yield from h.send(ACK)
                toggle ^= 1
                self.got.append(data)
                break
            else:
                raise AssertionError("message %d never came back" % k)
        # Three packets the chip must keep to itself.
        for body in (udp(b"WRONGMRK", 1, mark=b"MIMIC-TX\x01\x08"), udp(b"WRONGPRT", 2, dport=47001),
                     udp(b"OTHER PC", 3, src=(169, 254, 41, 38))):
            pc.say(body, 200)
            for _ in range(30):
                yield from h.idle(300)
                yield from h.send(usb.token("IN", ADDRESS, 1))
                assert (yield from h.receive()) == NAK
        # The control: with the chip stopped, nobody answers.
        self.phase = "stop it"
        while self.phase != "stopped":
            yield from h.idle(8)
        pc.say(udp(self.messages[0], 4), 200)
        for _ in range(30):
            yield from h.idle(300)
            yield from h.send(usb.token("IN", ADDRESS, 1))
            assert (yield from h.receive()) is None
        self.phase = "done"
        while True:
            yield from h.idle(40)

    def play(self):
        self.sim = Sim(pads=self.laptop.pads, mid=self.laptop.mid)
        self.laptop.attach(self.sim)
        self.bus = Paced(self.sim.bus)
        flow, address = two_networks.run(Host(self.bus), self.log, running=lambda: True)
        assert address == ADDRESS
        assert flow[26:30] == bytes([169, 254, 41, 37])
        used = self.bus.count
        self.phase = "alone"
        while self.phase != "stop it":
            self.sim.run(500)
        assert self.bus.count == used
        Host(self.bus).set_enabled(0)
        self.phase = "stopped"
        while self.phase != "done":
            self.sim.run(500)
        return self

    def check(self):
        """What must be true however the session was run."""
        losses = 2 * len(self.lose_ack)
        assert self.got == self.messages and self.repeats == losses and self.missed == 0 and self.naks > 0
        # A packet of 60 bytes right before ours (the ARP question, kind 0, or a damaged one of our own)
        # can cost one repeat. No other neighbour does, and no message needs two.
        assert set(self.again) <= {k for k in range(len(self.messages)) if k % 9 == 0 or k % 4 == 1}
        assert len(self.again) == len(set(self.again))
        assert self.record[1] == two_networks.DEVICE and two_networks.CONFIGURATION in self.record
        names = dict(r for r in self.record if isinstance(r, tuple))
        assert b"WINUSB" in names["compatible ID"] and len(names["properties"]) > 100


def test_the_bench_session():
    messages = [b"\x01the qui", b"\x02ck brow", b"\x03n fox  ", bytes(8), b"\xff" * 8, b"\x06jumped!", b"\x07 lazy  ",
                bytes(range(8)), b"\x09last one"[:8]]
    messages += [bytes([k] + [k * 37 + i * 91 & 255 for i in range(7)]) for k in range(10, 22)]
    s = Session(messages, lose_ack=(2, 5)).play()
    s.check()
    assert s.lines[0].startswith("1 of 3") and "after 3 other and 1 damaged" in s.lines[1]
    assert s.lines[-1].startswith("3 of 3")
    print("\n".join(s.lines))
