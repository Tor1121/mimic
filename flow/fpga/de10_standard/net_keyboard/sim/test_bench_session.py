# SPDX-License-Identifier: Apache-2.0
"""The whole bench session on the model: pico/net_keyboard.py as it is, over
SPI, with a simulated laptop on both cables and the reports that
pc/type_over_ethernet.py makes."""
import net_keyboard
import resident
from laptop import Laptop, chatter, sof, udp
from mimic import peers_usb as usb
from mimic.host import Host
from mimic.sim import Sim
from mimic.spi import SpiBus, SpiModel
from type_over_ethernet import strokes

ADDRESS = 31
ACK, NAK = usb.handshake("ACK"), usb.handshake("NAK")


def keys_to_text(reports):
    """What a computer types: a key counts when it was not down before. From
    the HID usage tables, not from the program that made the reports."""
    out, down = "", set()
    for r in reports:
        assert len(r) == 8 and r[1] == 0 and r[0] in (0, 2)
        now = {k for k in r[2:] if k}
        for k in sorted(now - down):
            if 4 <= k <= 29:
                out += chr(ord("A" if r[0] else "a") + k - 4)
            elif 30 <= k <= 39:
                out += ("!@#$%^&*()" if r[0] else "1234567890")[k - 30]
            else:
                out += {(0x28, 0): "\n", (0x2C, 0): " ", (0x36, 0): ",", (0x37, 0): ".", (0x38, 2): "?"}[k, r[0]]
        down = now
    assert not down, "a key is still down"
    return out


def windows(h, record):
    """The requests in the order of witness/2026-12-21-usb-keyboard-pico.txt,
    up to the point where the keyboard is configured."""
    yield from h.reset(400)
    yield from h.idle(400)
    record.append((yield from usb.control(h, 0, usb.get_descriptor(1, 0, 64), give_up_after=1)))
    yield from h.reset(400)
    yield from h.idle(400)
    assert (yield from usb.control(h, 0, [0, 5, ADDRESS, 0, 0, 0, 0, 0])) == b""
    yield from h.idle(400)
    for kind, index, length in ((1, 0, 18), (2, 0, 255), (3, 0, 255), (3, 1, 255), (1, 0, 18), (2, 0, 9), (2, 0, 34)):
        record.append((yield from usb.control(h, ADDRESS, usb.get_descriptor(kind, index, length))))
    assert (yield from usb.control(h, ADDRESS, [0, 9, 1, 0, 0, 0, 0, 0])) == b""


def afterwards(h, record):
    """And what it asks once the HID driver is there: SET_IDLE, the report
    descriptor (with 64 to spare), the names again."""
    assert (yield from usb.control(h, ADDRESS, [0x21, 0x0A, 0, 0, 0, 0, 0, 0])) == b""
    n = len(net_keyboard.REPORT) + 64
    record.append((yield from usb.control(h, ADDRESS, [0x81, 6, 0, 0x22, 0, 0, n, 0])))
    for index in (1, 0, 1):
        record.append((yield from usb.control(h, ADDRESS, usb.get_descriptor(3, index, 255))))


def test_the_first_packet_after_the_switch_counts():
    """No earlier traffic, no second copy. Machine 1 starts in a page that the
    host has written to its program memory, not in one from the store."""
    done = []

    def script(pc, h):
        while not done:
            yield from h.idle(8)
        pc.say(udp(strokes("a")[0], 1), 100)
        for _ in range(6):
            yield from h.idle(3000)
            yield from h.send(usb.token("IN", ADDRESS, 1))
            answer = yield from h.receive()
            if answer != NAK:
                done.append(usb.unpack_data(answer))
                yield from h.idle(3)
                yield from h.send(ACK)
        done.append("end")
        while True:
            yield from h.idle(40)
    pc = Laptop(script)
    sim = Sim(pads=pc.pads, mid=pc.mid)
    pc.attach(sim)
    host = Host(SpiBus(SpiModel(sim.bus).xfer))
    host.clear()
    flow = resident.learn(udp(bytes(8), 7))
    resident.early(host, flow)
    resident.play(resident.switch(host, flow, ADDRESS), host.bus.xfer)
    done.append("on")
    while done[-1] != "end":
        sim.run(100)
    assert [(n, bytes(d)) for n, d in done[1:-1]] == [("DATA0", strokes("a")[0])]


class Session:
    """`states` go out twice each. first / second lose the numbered copies.
    interval: clocks between the computer's questions to endpoint 1 while the
    Pico is there. It never stops asking, and must get an answer every time."""
    def __init__(self, states, first=(), second=(), lose_ack=(), noise=True, interval=150000, spi_clocks=8):
        self.states, self.first, self.second, self.lose_ack = states, set(first), set(second), set(lose_ack)
        self.noise, self.interval, self.spi_clocks = noise, interval, spi_clocks
        self.phase, self.lines, self.record = "learn", [], []
        self.got, self.asked, self.missed, self.naks, self.repeats, self.number = [], 0, 0, 0, 0, 100
        self.toggle = 0
        self.switched = None
        self.laptop = Laptop(self.script)

    def log(self, *words):
        line = " ".join(str(w) for w in words)
        self.lines.append(line)
        if line == "plug in the USB plug now":
            self.phase = "plug"

    def ask(self, h, lose=False):
        """One question to endpoint 1, as the HID driver repeats it for ever."""
        yield from h.send(sof(self.number))
        self.number += 1
        yield from h.idle(20)
        yield from h.send(usb.token("IN", ADDRESS, 1))
        self.asked += 1
        answer = yield from h.receive()
        if answer is None:
            self.missed += 1
            return
        if answer == NAK:
            self.naks += 1
            return
        name, data = usb.unpack_data(answer)
        if lose:                                    # the computer has it, but its acknowledgement gets lost
            self.repeats += 1
            yield from h.idle(20)
            if name == "DATA%d" % self.toggle:
                self.toggle ^= 1
                self.got.append(bytes(data))
            return
        yield from h.idle(3)
        yield from h.send(ACK)
        if name == "DATA%d" % self.toggle:          # else it has it already
            self.toggle ^= 1
            self.got.append(bytes(data))

    def script(self, pc, h):
        while "waiting for a packet" not in "".join(self.lines):
            yield from h.idle(8)
        yield from h.idle(30000)                            # the capture programs are in by then
        for body in chatter()[:3]:
            pc.say(body, 2000)
            yield from h.idle(20000)
        greeting = 0x0102
        while self.phase == "learn":                        # as the laptop's program: twice a second
            pc.say(udp(bytes(8), greeting), 2000, damage=greeting == 0x0102)
            greeting += 1
            for _ in range(4000):
                if self.phase == "learn":
                    yield from h.idle(8)
        while self.phase != "plug":
            yield from h.idle(8)
        yield from windows(h, self.record)
        yield from self.ask(h)
        yield from afterwards(h, self.record)
        while self.phase != "alone":
            pc.say(udp(bytes(8), greeting), 2000)           # the greetings go on
            greeting += 1
            yield from self.ask(h)
            until = pc.n + self.interval
            while pc.n < until and self.phase != "alone":
                yield from h.idle(8)
        self.before = list(self.got)
        del self.got[:]
        last = pc.n
        for k, keys in enumerate(self.states):
            start = pc.n
            if self.noise:
                pc.say(chatter(k)[k % 9][:400], 100)
            ident = 0xFFF0 + 2 * k
            end = pc.say(udp(keys, ident & 0xFFFF), 9000, damage=k in self.first)
            end = pc.say(udp(keys, ident + 1 & 0xFFFF), end - pc.n + 9000, damage=k in self.second)
            # Time to collect it, also after the longest frame (one of the chatter).
            while pc.n < max(start + 60000, end + 30000):
                yield from h.idle(8)
                if pc.n - last >= 24000:
                    last = pc.n
                    yield from self.ask(h, k in self.lose_ack)
        for _ in range(4):
            yield from h.idle(1500)
            yield from self.ask(h)
        self.typed = list(self.got)
        # Packets the chip must keep to itself.
        a = strokes("a")[0]
        for body in (udp(a, 1, mark=b"MIMIC-TX\x01\x08"), udp(a, 2, dport=47001), udp(a, 3, src=(169, 254, 41, 38))):
            pc.say(body, 200)
            for _ in range(10):
                yield from h.idle(1500)
                yield from self.ask(h)
        assert self.got == self.typed
        # The control: with the chip stopped, nobody answers.
        self.phase, missed = "stop it", self.missed
        while self.phase != "stopped":
            yield from h.idle(8)
        for _ in range(5):
            yield from h.idle(300)
            yield from self.ask(h)
        assert self.missed == missed + 5
        self.missed = missed
        self.phase = "done"
        while True:
            yield from h.idle(40)

    def play(self, upper=None):
        self.sim = Sim(pads=self.laptop.pads, mid=self.laptop.mid)
        self.laptop.attach(self.sim)
        if upper is not None:
            # Use the host bus so the Verilog replay sees the same contents.
            host = self.sim.host
            assert host.store_banks(host=1) == 1
            host.store_write(0, upper)
            assert host.store_banks() == 0
        spi, used = SpiModel(self.sim.bus, clk_per_bit=self.spi_clocks), [0, 0]

        def xfer(tx):
            used[0] += 1
            return spi.xfer(tx)

        def during(tx):
            if self.switched is None:
                self.switched = self.laptop.n, self.asked
            return xfer(tx)
        # The Pico's milliseconds, scaled as the computer's questions are.
        quiet, net_keyboard.QUIET = net_keyboard.QUIET, 40      # not two seconds
        try:
            flow, address = net_keyboard.run(Host(SpiBus(xfer)), self.log, running=lambda: True, xfer=during,
                                             clock=lambda: self.laptop.n * net_keyboard.INTERVAL // self.interval)
        finally:
            net_keyboard.QUIET = quiet
        self.switched = self.laptop.n - self.switched[0], self.asked - self.switched[1]
        assert address == ADDRESS
        assert flow[26:30] == bytes([169, 254, 41, 37])
        self.phase, before = "alone", used[0]
        while self.phase != "stop it":
            self.sim.run(500)
        assert used[0] == before, "nobody touched the chip"
        Host(SpiBus(xfer)).set_enabled(0)
        self.phase = "stopped"
        while self.phase != "done":
            self.sim.run(500)
        return self

    def check(self):
        print("\n".join(self.lines))
        print("%d questions, %d without an answer, switch took %d clocks with %d questions in it"
              % (self.asked, self.missed, *self.switched))
        assert self.missed == 0, "the computer asked and nobody answered"
        assert self.record[1] == net_keyboard.DEVICE and net_keyboard.CONFIGURATION in self.record
        assert net_keyboard.REPORT in self.record and net_keyboard.NAME in self.record
        assert set(self.before) == {bytes(8)}, "nothing is typed before the switch"
        print("states sent %d, new reports collected %d" % (len(self.states), len(self.typed)))
        return keys_to_text(self.typed)


def test_the_bench_session():
    text = "Hello, Mimic!  aa?\n"
    states = strokes(text)
    # Of three states one loses its first copy, one its second. A lost
    # acknowledgement keeps the report in the chip, and the first copy of the
    # next state may then find it busy. So that state keeps both.
    s = Session(states, first=range(0, len(states), 3), second=range(1, len(states), 3), lose_ack=(4, 10, 16)).play()
    assert s.check() == text
    assert [r for i, r in enumerate(s.typed) if not i or r != s.typed[i - 1]] == states
    assert s.repeats and s.naks
    assert s.lines[0].startswith("1 of 3") and "after 3 other and 1 damaged" in s.lines[1]
    assert s.lines[-1].startswith("3 of 3") and s.switched[1] == 0      # and no line that says it was too slow


def test_a_state_that_is_lost_twice_is_the_only_one_missing():
    states = strokes("abcd")
    s = Session(states, first=(1,), second=(1,), noise=False).play()
    assert s.check() == "acd"


def test_session_leaves_upper_bank_intact():
    upper = [0xA500 ^ i for i in range(1024)]
    s = Session(strokes("Hi 1")).play(upper=upper)
    assert s.check() == "Hi 1"
    host = s.sim.host
    assert host.store_banks(host=1) == 1
    assert host.store_read(0, len(upper)) == upper
