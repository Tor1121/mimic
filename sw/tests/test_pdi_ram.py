"""Two PDI instructions, with the programmer from the held-out round."""
import importlib.util
from pathlib import Path
import random

import pytest

import sigrok
from mimic.drivers.pdi_ram import PdiRam
from mimic.sim import Sim


def bench(image, half, pin):
    p = Path(__file__).resolve().parents[2] / "verif/heldout/runs2/avr_pdi/pdi_peer.py"
    spec = importlib.util.spec_from_file_location("heldout_pdi", p)
    peer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(peer)
    master = None
    sim = Sim(pads=lambda: master.pads() if master else 3 << pin)
    dev = PdiRam(sim.host, image, data=pin)
    master = peer.PdiProgrammer(sim, data=pin, clk=pin + 1, half=half)
    return sim, dev, master


def finish(sim, master):
    for _ in range(150):
        sim.run(500)
        if not master.busy():
            sim.run(120)
            assert not sim.oe[-1] and not master.collisions
            assert min(master.guard) >= 2
            return
    pytest.fail("no PDI answer")


@pytest.mark.parametrize("half,pin", [(5, 0), (6, 6), (20, 1)])
def test_pdi_ram(half, pin):
    rng = random.Random(574)
    mem = bytearray(rng.randrange(256) for _ in range(1024))
    sim, dev, master = bench(mem, half, pin)
    answers, lines = [], []
    # Read, store and immediately read again. Include page boundaries.
    for a in [0, 255, 256, 1023, 829, 510, 511, 512, 1, 913]:
        addr = [a & 255, a >> 8]
        for write in (False, True):
            if write:
                mem[a] ^= rng.randrange(1, 256)
                master.queue([0x44, *addr, mem[a]], gap=0)
                lines.append(f"STS 0x{a:04x} 0x{mem[a]:02x}")
            master.queue([4, *addr], answer=1)
            answers.append([(mem[a], True, True)])
            lines.append(f"LDS 0x{a:04x} 0x{mem[a]:02x}")
    finish(sim, master)
    assert master.answers == answers
    dev.stop()
    assert dev.image() == mem
    if sigrok.HAVE and half == 5:
        wave = sigrok.pack(master.ck_wave, master.wire_wave)
        judge = "avr_pdi:reset=0:data=1"
        assert sigrok.decode(wave, 40_000_000, judge, "avr_pdi=cmd-data", channels=2) == lines
        assert not sigrok.decode(wave, 40_000_000, judge, "avr_pdi=parity-err:stop-err", channels=2)


def test_corrupt_store_then_retry():
    sim, dev, master = bench(bytes(16), 5, 0)
    for i in range(4):
        master.queue([0x44, i, 0, 0xDB], gap=0)
        master.jobs[-1][0][12 * i + 9] ^= 1         # one wrong parity bit
    for op in (0x45, 0xC4):
        master.queue([op, 4, 0, 0xDB], gap=0)
    master.queue([0x44, 5, 0, 0xDB], gap=0)
    for i in range(6):
        master.queue([4, i, 0], answer=1)
    finish(sim, master)
    expected = bytes(5) + b"\xdb" + bytes(10)
    assert master.answers == [[(b, True, True)] for b in expected[:6]]
    dev.stop()
    assert dev.image() == expected


def test_invalid_pdi_pads_and_image():
    for pin, data in [(-1, [1]), (7, [1]), (0, []), (0, [256]), (2, bytes(1025))]:
        with pytest.raises(ValueError):
            PdiRam(None, data, pin)
