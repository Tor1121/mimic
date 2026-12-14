"""UM0470 §§3.2–3.6. A pad-level STM8 peer and the independent sigrok judge."""
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[3] / "sw")]

from mimic.asm import assemble
from mimic.sim import Sim

from driver import Swim, SwimTarget

CLOCK = 40_000_000
SOURCE = (HERE / "swim.pio").read_text()


class Target:
    """Observe the tool's actual open-drain pulses, reply one clock at a time.

    A small RAM and the SWIM control register suffice for these exchanges.
    No access to the driver's requests, queues or state machine registers.
    """
    def __init__(self, div=4, entry=False, spi=False):
        self.div = div
        self.cell = 22
        self.memory = {0x7f80: 0 if entry else 0xa2}
        self.resets = 0
        self.busy = self.corrupt = False
        self.responses = []
        self.peer = self.run(entry)
        self.sim = Sim(pads=self.pads, spi=spi)

    @property
    def t(self):
        return len(self.sim.oe)

    def pads(self):
        oe = self.sim.oe[-1] if self.t else 0
        assert not oe or not (oe & self.sim.out[-1])
        self.low = oe & 1
        self.reset = oe & 2
        external = next(self.peer)
        assert not (self.low and not external), "both driving"
        return (external | 2) & ~oe

    def pulse(self):
        while not self.low:
            yield 1
        start = self.t
        while self.low:
            yield 1
        return start, self.t - start

    def sync(self):
        yield from [1] * 80
        yield from [0] * (128 * self.div)
        yield from [1] * 12

    def receive(self, size):
        """Check each low width and the full falling-edge spacing."""
        bits = []
        for i in range(size):
            start, width = yield from self.pulse()
            if i == 0 and width == 128 * self.div:
                self.cell = 22
                self.memory[0x7f80] &= ~16
                yield from self.sync()
                return (yield from self.receive(size))
            if i:
                assert start == end, (start, end, bits)
            end = start + self.div * self.cell
            assert width in (2 * self.div, (self.cell - 2) * self.div), (start, width)
            bits.append(int(width == 2 * self.div))
        while self.t < end:
            assert not self.low
            yield 1
        if size == 1:
            self.responses.extend(bits)
            return bits[0]
        assert bits[0] == 0 and sum(bits) % 2 == 0, bits
        return int("".join(map(str, bits[1:-1])), 2)

    def send(self, bits):
        for bit in bits:
            low = 2 if bit else self.cell - 2
            yield from [0] * (low * self.div)
            yield from [1] * ((self.cell - low) * self.div)

    def take(self, size=10, busy=False):
        value = yield from self.receive(size)
        if busy and self.busy:
            self.busy = False
            yield from self.send([0])
            assert (yield from self.receive(size)) == value
        yield from self.send([1])
        return value

    def run(self, entry):
        if entry:
            first, width = yield from self.pulse()
            assert self.reset and width == 640
            for half in [20000] * 4 + [10000] * 4:
                start, low = yield from self.pulse()
                assert self.reset and start == first + width + half and low == half
                first, width = start, low
            yield from self.sync()
        while True:
            cmd = yield from self.take(5)
            if cmd == 0:
                self.resets += 1
                continue
            assert cmd in (1, 2)
            count = yield from self.take()
            addr = 0
            for _ in range(3):
                addr = addr * 256 + (yield from self.take())
            for a in range(addr, addr + count):
                assert a == 0x7f80 or self.memory[0x7f80] & 0x60 == 0x20
                if cmd == 2:
                    data = yield from self.take(busy=True)
                    if a == 0x7f80:
                        data |= self.memory[a] & 2
                    self.memory[a] = data
                else:
                    bits = [int(c) for c in format(self.memory[a], "08b")]
                    for _ in range(2):
                        bad = self.corrupt
                        self.corrupt = False
                        yield from self.send([1] + bits + [(sum(bits) + bad) % 2])
                        accepted = yield from self.receive(1)
                        assert accepted == int(not bad)
                        if accepted:
                            break
                    assert accepted
            if entry:
                assert self.reset and self.memory[0x7f80] == 0xa0
                while self.reset:
                    yield 1
                for _ in range(40000):
                    assert not self.low
                    yield 1
                self.memory[0x7f80] |= 2
                entry = False
            self.cell = 10 if self.memory[0x7f80] & 16 else 22


def bench(source=SOURCE, **kwargs):
    peer = Target(**kwargs)
    return peer, Swim(peer.sim.host, assemble(source), swim_hz=CLOCK // peer.div)


def judge(sim):
    """Binary input supplies samplerate too late for SWIM's start callback.
    Package the unchanged samples as a native session before decoding."""
    sim.run(1000)
    samples = bytes(v & 1 for v in sim.inp)
    with tempfile.TemporaryDirectory() as path:
        raw = Path(path) / "swim.bin"
        session = Path(path) / "swim.sr"
        raw.write_bytes(samples)
        env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
        subprocess.run(["sigrok-cli", "-I", f"binary:numchannels=1:samplerate={CLOCK}",
                        "-i", raw, "-o", session], env=env, check=True, timeout=60)
        result = subprocess.run(
            ["sigrok-cli", "-i", session, "-P", "swim:swim=0", "-A",
             "swim=enterseq:cmd:cmd-unknown:bytes:address:data-write:data-read:ack:nack"],
            env=env, text=True, capture_output=True, timeout=60)
    assert result.returncode == 0 and "Traceback" not in result.stderr, result.stderr
    return [line.split(": ", 1)[1] for line in result.stdout.splitlines() if ": " in line]


def transaction(write, addr, data):
    out = ["ack", "write on-the-fly" if write else "read on-the-fly",
           "ack", f"byte count 0x{len(data):02x}", "ack", "ack", "ack", f"address 0x{addr:06x}"]
    for b in data:
        out.extend(["ack", f"0x{b:02x}"])
    return out


def cases():
    rng = random.Random(470)
    return [(rng.randrange(1 << 23), rng.randbytes(n)) for n in (1, 4, 9)]


@pytest.mark.parametrize("div", [4, 5])
def test_all_commands(div):
    peer, tool = bench(div=div, entry=div == 5)
    expected = []
    if div == 5:
        tool.enter()
        expected += ["synchronization frame", "enter sequence", "synchronization frame"]
        expected += transaction(True, 0x7f80, b'\xa0')
    tool.link_reset()
    expected += ["synchronization frame"] * 2
    tool.check_access()
    expected += transaction(False, 0x7f80, b'\xa2')
    for high in (False, True):
        if high:
            tool.high_speed()
            expected += transaction(False, 0x7f80, b'\xa2')
            expected += transaction(True, 0x7f80, b'\xb0')
        for addr, payload in cases():
            tool.write(addr, payload)
            peer.sim.run(32)  # let the peer finish its ACK and commit the write
            assert bytes(peer.memory[addr + i] for i in range(len(payload))) == payload
            assert tool.read(addr, len(payload)) == payload
            expected += transaction(True, addr, payload)
            expected += transaction(False, addr, payload)
    tool.system_reset()
    assert judge(peer.sim) == expected + ["ack", "system reset"]
    assert peer.resets == 1


def test_bad_program():
    # A broken middle portion always holds the wire low. Even parity
    # survives this fault, but WOTF becomes a different legal command.
    broken = SOURCE.replace("out pindirs, 1", "out null, 1", 1)
    for source, command in [(SOURCE, "write on-the-fly"), (broken, "system reset")]:
        peer, tool = bench(source)
        tool.link_reset()
        tool._send(2, 3)
        result = judge(peer.sim)
        assert result == ["synchronization frame"] * 2 + ["ack", command]
        assert (result[-1] == "write on-the-fly") == (source == SOURCE)


def test_retry_over_spi():
    peer, tool = bench(spi=True)
    tool.link_reset()
    tool.high_speed()
    peer.busy = peer.corrupt = True
    data = b'\xa5\x5a'
    tool.write(0x146, data)
    assert tool.read(0x146, 2) == data
    assert judge(peer.sim).count("nack") == 2
    assert peer.responses == [1, 0, 1, 1]


def test_max_count():
    peer, tool = bench()
    tool.link_reset()
    tool.high_speed()
    data = bytes(range(255))
    tool.write(0, data)
    assert tool.read(0, 255) == data
    both = transaction(True, 0, data) + transaction(False, 0, data)
    assert judge(peer.sim)[-len(both):] == both


def test_status_guards():
    peer, tool = bench()
    tool.link_reset()
    peer.memory[0x7f80] = 0xe0  # NO_ACCESS set, HSIT clear
    with pytest.raises(OSError, match="access unavailable"):
        tool.check_access()
    with pytest.raises(OSError, match="not trimmed"):
        tool.high_speed()
    assert peer.cell == 22


def test_reset_from_high_speed():
    peer, tool = bench()
    tool.link_reset()
    tool.high_speed()
    assert tool.read(0x7f80, 1) == b'\xb2'
    tool.link_reset()
    assert tool.read(0x7f80, 1) == b'\xa2'
    assert peer.cell == 22


class Wire:
    """Two chips on one pulled-up line. Each host bus access advances both."""
    def __init__(self):
        self.busy = False
        self.a = Sim(pads=lambda: self.sample(self.b))
        self.b = Sim(pads=lambda: self.sample(self.a))

    def sample(self, other):
        if self.busy:
            return self.level
        assert len(self.a.oe) == len(self.b.oe)
        drivers = 0
        for chip in (self.a, self.b):
            if chip.oe and chip.oe[-1] & 1:
                assert chip.out[-1] & 1 == 0
                drivers += 1
        assert drivers <= 1
        self.level = 1 - drivers
        self.busy = True
        other.run(1)
        self.busy = False
        return self.level


def test_both_roles():
    wire = Wire()
    programs = assemble(SOURCE)
    tool = Swim(wire.a.host, programs, swim_hz=10_000_000)
    tool._load("swim", high=True)
    target = SwimTarget(wire.b.host, programs)
    expected = []
    for addr, data in cases():
        fields = bytes([len(data)]) + addr.to_bytes(3, "big")
        tool.write(addr, data)
        actual = target.request()
        assert actual == b'\x02' + fields + data
        target.answer(actual[5:])
        assert tool.read(addr, len(data)) == data
        assert target.request() == b'\x01' + fields
        expected += transaction(True, addr, data)
        expected += transaction(False, addr, data)
    tool.system_reset()
    assert target.request() == b'\0'
    assert judge(wire.a) == expected + ["ack", "system reset"]
