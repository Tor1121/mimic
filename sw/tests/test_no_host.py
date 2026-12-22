"""The no-host demonstrations and controls for the evidence they produce."""
from pathlib import Path
import sys

import pytest

from mimic.host import Host
from mimic.spi import SpiBus
from mimic.peers import I2CController, I2CSlave
from mimic.peers_eth import wire_bits
from mimic.sim import Sim

SW = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SW / "no_host"))
sys.path.insert(0, str(SW / "board"))

import bench
import demo
import pico_demo


@pytest.mark.parametrize("kind", ["i2c", "ethernet"])
def test_model_with_spi(tmp_path, kind):
    b = bench.Bench(kind)
    b.model()
    b.save(tmp_path)
    # A single illicit select, even without a clock, spoils the proof.
    k = b.cut + 10
    b.rows[k] = (0,) + b.rows[k][1:]
    with pytest.raises(AssertionError):
        b.save(tmp_path / "bad")


def observation(a, p, data):
    return ["S", (a * 2, True), (p, True), "S", (a * 2 + 1, True)] + [
        (v, i + 1 < len(data)) for i, v in enumerate(data)]


def test_sparse_wrap_alias_and_repeated_pointer():
    heard = ["S", (0xb0, False)] + observation(0x55, 255, [255, 7, 8])
    addr, data, seen = demo.image(heard + observation(0x55, 255, [255]))
    assert addr == 0x55 and seen == [0, 1, 255]
    assert data == b"\x07\x08" + b"\xff" * 254
    for other in (observation(0x50, 10, [1]), observation(0x55, 0, [3]),
                  ["S", (0xaa, True)], observation(0x55, 1, [])):
        with pytest.raises(ValueError):
            demo.image(heard + other)


def test_full_capture_through_board_calls():
    # Here the controller asks for all 256 bytes. Run the board's actual
    # capture/probe functions against an I2C port on the simulated pins.
    b = bench.Bench("i2c")
    b.memory = I2CSlave(0x50)
    original = bytes((i * 73 + 15) & 255 for i in range(256))
    b.memory.mem[:] = original
    sim = Sim(pads=lambda: b.sample(sim.model.pads_out, sim.model.pads_oe, 1))

    class Port:
        pending = []
        reads = []

        def transact(self, item):
            b.ctl = I2CController(self.pending + [item], half=50)
            self.pending.clear()
            for _ in range(4000):
                sim.run(80)
                if b.ctl.done:
                    break
            assert b.ctl.done
            result = b.ctl.results[-1]
            if result in (None, -1):
                raise OSError()
            return result

        def writeto(self, address, data, stop=True):
            if not stop:
                self.pending.append(("w", address, data, True))
                return len(data)
            return self.transact(("w", address, data))

        def readfrom(self, address, count):
            data = self.transact(("r", address, count))
            self.reads.append(data)
            return data

    port = Port()
    events = pico_demo.capture(sim.host, bench.CODE, port, full=True)
    b.memory = None
    address, known = demo.replace(sim.host, bench.CODE, events)
    assert address == 0x50 and known == list(enumerate(original))
    b.cut = len(b.rows)
    pico_demo.probe(port)
    assert port.reads == [original, original[17:22], original[16:18] + b"\x31\xa2" + original[20:21], b"\x31\xa2"]


def test_pico_half_bits_and_store_dependency():
    arp, ping = bench.ARP, bench.PING
    packets = pico_demo.packets()
    for packet, request in zip(packets[2:], (arp, ping, arp, ping)):
        levels = [word >> i & 1 for word in packet for i in range(32)]
        expected = [s for bit in wire_bits(request) for s in (1 - bit, bit)]
        assert levels == expected + [1] * 6 + [0] * 26

    # Change only a bit of the stored FCS before enabling. The decoded
    # reply must change exactly there, even on the second request.
    sim = Sim()
    enable = sim.host.set_enabled

    def corrupt(mask, enabled=True):
        if enabled and mask == 11:
            # Replay sees the same fault through the host bus.
            word, = sim.host.store_read(256, 1)
            sim.host.store_write(256, [word ^ 1])
        enable(mask, enabled)

    sim.host.set_enabled = corrupt
    demo.ethernet(sim.host, bench.CODE, bench.PEER, bench.SOURCE)
    for packet in packets:
        for word in packet:
            for i in range(32):
                sim.pads_in = (word >> i & 1) << 6
                sim.run(2)
        sim.run(3200)
    sent = bench.bursts([((o >> 4) & 1, (o >> 5) & 1, e == 48) for o, e in zip(sim.out, sim.oe)])
    assert len(sent) == 4
    for (_, wave), request in zip(sent, (arp, ping, arp, ping)):
        raw = bytearray(bench.frame_in(wave))
        if request == arp:
            with pytest.raises(AssertionError):
                bench.verify(raw, request)
            raw[-2] ^= 1
        bench.verify(raw, request)


@pytest.mark.parametrize("kind", ["i2c", "ethernet"])
def test_loader_matches_routed_spi(kind):
    transactions = iter(bench.audit(SW / "no_host" / "traces" / (kind + ".csv.gz")))

    def exchange(tx):
        expected, rx = next(transactions)
        assert tx == expected
        return rx

    host = Host(SpiBus(exchange))
    if kind == "i2c":
        listener = demo.listen(host, bench.CODE)
        demo.replace(host, bench.CODE, listener.read())
    else:
        demo.ethernet(host, bench.CODE, pico_demo.PEER, pico_demo.SOURCE)
    assert next(transactions, None) is None
