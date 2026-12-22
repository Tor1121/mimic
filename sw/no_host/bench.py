"""One pin experiment shared by the model and whole-chip simulations."""
import csv
import gzip
from pathlib import Path
import zlib

from mimic.peers import I2CController, I2CSlave, decode_i2c
from mimic.peers_eth import wire_bits
from mimic.sim import Sim
from test_ethernet_rx import bursts, frame_in

from assemble_demo import assemble_demo
from audit import audit
import demo

CODE = assemble_demo()
PEER = bytes.fromhex("020001020304")
SOURCE = bytes([169, 254, 77, 1])
MAC = bytes.fromhex("02004d696d63")
IP = bytes([169, 254, 77, 77])
ADDRESS = 0x50

# Independent peer vectors, including the IP and ICMP checksums. The
# sender adds FCS using the standard library, separately from the loader.
ARP = bytes.fromhex("ffffffffffff 020001020304 0806 0001080006040001 "
                    "020001020304 a9fe4d01 000000000000 a9fe4d4d") + bytes(18)
PING = bytes.fromhex("02004d696d63 020001020304 0800 4500002e0007400040014c7d "
                     "a9fe4d01 a9fe4d4d 08009d7912340001") + bytes(range(18))


def read(index, size):
    return [("w", ADDRESS, bytes([index]), True), ("r", ADDRESS, size)]


WATCH = read(0x10, 3) + read(0x13, 2)
PROBE = (read(0x11, 5) + [("w", ADDRESS, b"\x12\x31\xa2")] + read(0x10, 5)
         + [("w", 0x58, b"\x10"), ("r", 0x58, 1)] + read(0x12, 2))


class Controller(I2CController):
    """Keep one controller on the bus across the change of target."""
    paused = False

    def _script(self, transfers):
        yield from super()._script(transfers)
        self.paused = True
        while self.paused:
            yield
        yield from super()._script(PROBE)


class Bench:
    def __init__(self, kind):
        self.kind = kind
        self.memory = self.ctl = None
        self.sda = self.scl = 1
        self.rx = iter(())
        self.rows = []
        self.cut = None

    def sample(self, out, oe, spi):
        rd = next(self.rx, 0)
        if self.kind == "i2c":
            assert oe in (0, 4) and not out & oe
            if self.cut is None:
                assert not oe, "listener drove the wires"
            devices = [d for d in (self.ctl, self.memory) if d is not None]
            for d in devices:
                d.step(self.scl, self.sda)
            self.sda = int(not oe and all(d.sda_out for d in devices))
            self.scl = int(all(d.scl_out for d in devices))
        else:
            assert oe in (0, 48)
        low = int(self.memory is not None and not self.memory.sda_out)
        self.rows.append((spi, self.sda, self.scl, low, oe >> 2 & 1,
                          rd, out >> 4 & 1, out >> 5 & 1, oe >> 4 & 3))
        return (self.sda << 2) | (self.scl << 3) | (rd << 6)

    def model(self):
        # SpiModel is transaction-level. Serialize the actual exchanges
        # over their simulated clocks. The whole-chip test samples the SPI pins directly.
        def pads():
            return self.sample(sim.model.pads_out, sim.model.pads_oe, 1)
        sim = Sim(spi=True, pads=pads)

        def xfer(tx):
            start = len(self.rows)
            rx = sim.spi.xfer(tx)
            for i, (a, b) in enumerate(zip(tx, rx)):
                for bit in range(8):
                    data = ((a >> (7 - bit) & 1) << 2) | ((b >> (7 - bit) & 1) << 3)
                    for clock in range(8):
                        k = start + 64 * i + bit * 8 + clock
                        self.rows[k] = (data | (2 if clock >= 4 else 0),) + self.rows[k][1:]
            return rx

        sim.bus.xfer = xfer
        self.run(sim.host, sim.run)

    def run(self, host, wait):
        if self.kind == "i2c":
            self.watch(host, wait)
        else:
            self.ethernet(host, wait)
        wait(100)

    def watch(self, host, wait):
        listener = demo.listen(host, CODE)
        self.memory = I2CSlave(ADDRESS)
        self.memory.mem[16:22] = [0xde, 0xad, 0xbe, 0xef, 0xff, 0x42]
        self.ctl = Controller(WATCH, half=50)
        wait(15000)
        assert self.ctl.paused and self.ctl.results == [1, b"\xde\xad\xbe", 1, b"\xef\xff"]
        self.memory = None
        events = listener.read()
        wire = self.decoded(0)
        assert events == [e for e in wire if e != "P"]
        learned = demo.replace(host, CODE, events)
        self.cut = len(self.rows)
        assert learned == (ADDRESS, list(enumerate(b"\xde\xad\xbe\xef\xff", 16)))
        print("Learned", learned)
        self.ctl.paused = False
        wait(34000)
        assert self.ctl.done, self.ctl.results
        assert self.ctl.results[4:] == [1, b"\xad\xbe\xef\xff\xff", 3, 1, b"\xde\xad\x31\xa2\xff",
                                        -1, None, 1, b"\x31\xa2"], self.ctl.results
        wire = self.decoded(self.cut)
        assert wire.count("P") == 6
        i = wire.index((0xB0, False))
        assert wire[i-1:i+5] == ["S", (0xB0, False), "P", "S", (0xB1, False), "P"]
        print("After cutoff", wire)
        assert any(r[3] for r in self.rows[:self.cut])
        assert not any(r[3] for r in self.rows[self.cut:])
        assert any(r[4] for r in self.rows[self.cut:])

    def decoded(self, start):
        return decode_i2c([r[2] for r in self.rows[start:]], [r[1] for r in self.rows[start:]])

    def ethernet(self, host, wait):
        demo.ethernet(host, CODE, PEER, SOURCE)
        self.cut = len(self.rows)
        wrong = ARP[:41] + b"\x4e" + ARP[42:]
        other = ARP[:21] + b"\x02" + ARP[22:]
        peer = ARP[:11] + b"\x05" + ARP[12:27] + b"\x05" + ARP[28:]
        next_ping = PING[:36] + bytes.fromhex("9d7812340002") + PING[42:]
        assert checksum(next_ping[34:])
        wait(500)
        for name, req, crc, want in [
                ("wrong IP", wrong, None, False), ("bad FCS", ARP, bytes(4), False),
                ("ARP", ARP, None, True), ("other opcode", other, None, False),
                ("short", ARP[:-2], None, False), ("long", ARP + b"xx", None, False),
                ("ping", PING, None, True), ("changed peer", peer, None, False),
                ("new sequence", next_ping, None, False), ("ARP again", ARP, None, True),
                ("ping again", PING, None, True)]:
            bits = wire_bits(req, crc)
            levels = [v for b in bits for v in (1 - b, 1 - b, b, b)]
            self.rx = iter(levels + [1] * 12)
            start = len(self.rows)
            wait(len(levels) + 3500)
            sent = bursts([(r[6], r[7], r[8] == 3) for r in self.rows[start:]])
            assert len(sent) == int(want), (name, [(i, len(b)) for i, b in sent])
            if want:
                when, wave = sent[0]
                assert when >= len(levels) + 384
                raw = frame_in(wave)
                verify(raw, req)
                print(name, "gap", when - len(levels), "clocks", raw.hex())
            else:
                print(name, "silent")

    def save(self, directory):
        path = Path(directory) / (self.kind + ".csv.gz")
        path.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(path, "wt", newline="") as f:
            writer = csv.writer(f)
            writer.writerow("cycle stopped cs_n sck mosi miso sda scl eeprom_low mimic_low rd td_p td_n td_oe".split())
            previous = None
            for cycle, (spi, *signals) in enumerate(self.rows):
                pins = [int(cycle >= self.cut)] + [(spi >> b) & 1 for b in range(4)] + signals
                if pins != previous or cycle == len(self.rows) - 1:
                    writer.writerow([cycle] + pins)
                    previous = pins
        audit(path)


def checksum(data):
    s = sum(int.from_bytes(data[i:i+2], "big") for i in range(0, len(data), 2))
    while s >> 16:
        s = (s >> 16) + (s & 65535)
    return s == 65535


def verify(raw, req):
    assert len(raw) == 72 and raw[:8] == b"\x55" * 7 + b"\xd5"
    body = raw[8:-4]
    assert raw[-4:] == zlib.crc32(body).to_bytes(4, "little")
    assert body[:14] == PEER + MAC + req[12:14]
    if req[13] == 6:
        assert body[14:] == bytes.fromhex("0001080006040002") + MAC + IP + PEER + SOURCE + bytes(18)
    else:
        assert body[14:26] == req[14:26] and body[26:34] == IP + SOURCE
        assert body[34:36] == bytes(2) and body[38:] == req[38:]
        assert checksum(body[14:34]) and checksum(body[34:])


if __name__ == "__main__":
    for kind in ("ethernet", "i2c"):
        bench = Bench(kind)
        bench.model()
        bench.save("model")
