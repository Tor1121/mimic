"""Pytest functions with a standalone stdlib entry point for offline benches."""

import hashlib
import itertools
import time

from mimic import regs
from mimic.sim import Sim

import driver


SEEDS = (10, 24, 8)
EXPECTED = [
    [{"model": "TR-502MSV", "id": 10, "socket_id": "2", "command": "DIM", "mic": "CHECKSUM"}],
    [{"model": "TR-502MSV", "id": 24, "socket_id": "2", "command": "DIM", "mic": "CHECKSUM"}],
    [{"model": "TR-502MSV", "id": 8, "socket_id": "2", "command": "DIM", "mic": "CHECKSUM"}],
]
NAMES = {0: "1", 2: "3", 4: "2", 6: "4"}
ACTIONS = {0: "OFF", 1: "BRIGHT", 2: "ON", 3: "DIM"}


def _reading(ident, socket, action):
    return [dict(model="TR-502MSV", id=ident, socket_id=NAMES.get(socket, "ALL"),
                 command=ACTIONS[action], mic="CHECKSUM")]


def _packet(ident, socket, action):
    # Test stimulus only. XOR the specified positions in a string in wire order.
    fields = f"1{ident:012b}{socket:03b}{action:02b}0"
    a = int(fields[13]) ^ int(fields[15]) ^ int(fields[17])
    b = int(fields[14]) ^ int(fields[16])
    return fields + str(a) + str(b)


def _samples(bits, gap=9000, widths=None):
    samples = bytearray()
    for i, bit in enumerate(bits):
        high, low = (74, 140) if bit == "1" else (140, 74)
        samples.extend(b"\1" * (widths or {}).get(i, high))
        samples.extend(b"\0" * (gap if i == len(bits) - 1 else low))
    return samples


def _inspect_tx(sim):
    # All clocks including released setup, driven idle and the last space.
    assert driver.TX_HZ == 50_000
    assert len(sim.pc) == len(sim.inp) == len(sim.oe) == len(sim.out) == 6875
    assert all(v == 0 for v in sim.inp)
    assert sim.oe == [0] * 167 + [1] * (6875 - 167)
    assert sim.out == sim.line(0)
    runs = [(level, sum(1 for _ in group)) for level, group in itertools.groupby(sim.line(0))]
    assert runs[0] == (0, 198) and len(runs) == 43
    bits = ""
    for i, ((high, mark), (low, space)) in enumerate(zip(runs[1::2], runs[2::2])):
        assert (high, low) == (1, 0)
        assert mark in (37, 70)
        assert space == (4500 if i == 20 else 107 - mark)
        assert all(1 <= n * 20 <= 100_000 for n in (mark, space))
        bits += "1" if mark == 37 else "0"
    return bits


def _interpret(bits):
    if len(bits) != 21 or bits[0] != "1" or bits[18] != "0":
        return []
    ident, socket, action = int(bits[1:13], 2), int(bits[13:16], 2), int(bits[16:18], 2)
    if bits != _packet(ident, socket, action):
        return []
    return _reading(ident, socket, action)


def _rx(samples, wrong=False):
    source = iter(())
    sim = Sim(pads=lambda: next(source, 0), store=True)
    driver.arm(sim, wrong)
    start = len(sim.inp)
    assert driver.RX_HZ == 100_000 and start == 285
    source = iter(samples)
    got = driver.receive(sim, len(samples))
    assert len(sim.inp) == start + len(samples) + 8500
    assert bytes(sim.inp) == bytes(start) + samples + bytes(8500)
    assert not any(sim.oe) and not any(sim.out)
    return got


def test_configuration():
    for direction in ("tx", "rx"):
        if direction == "tx":
            sim = driver.send(10)
            active = 2
        else:
            sim = Sim(store=True)
            driver.arm(sim)
            active = 3
        for addr in (regs.STORE_BANK, regs.PIO_COMPAT, regs.INPUT_SYNC_BYPASS,
                     regs.STREAM_TX, regs.STREAM_RX, regs.PAGE_LOAD,
                     regs.PIN_MATCH, regs.PIN_MATCH_B, regs.SYSCFG):
            assert sim.bus.read(addr) == 0
        for sm in range(active):
            assert sim.bus.read(regs.sm_reg(sm, regs.SM_CLKDIV)) == 1 << 16


def test_send():
    seeds = []
    for i in itertools.count():
        digest = hashlib.sha256(f"5:tr_502msv:{i}".encode()).digest()
        ident = int.from_bytes(digest, "big") % 63 + 1
        if ident not in seeds:
            seeds.append(ident)
        if len(seeds) == 3:
            break
    assert tuple(seeds) == SEEDS
    for wrong in (False, True):
        for ident, wanted in zip(SEEDS, EXPECTED):
            bits = _inspect_tx(driver.send(ident, wrong))
            got = _interpret(bits)
            print("tx", ident, wrong, bits, got)
            assert (got == wanted) is (not wrong)
            assert bits == _packet(ident, 4, 3)[:19] + ("11" if wrong else "01")


def test_receive():
    for wrong in (False, True):
        for ident, wanted in zip(SEEDS, EXPECTED):
            got = _rx(_samples(_packet(ident, 4, 3)), wrong)
            print("rx", ident, wrong, got)
            assert (got == wanted) is (not wrong)
            assert got == (_reading(4095 - ident, 3, 0) if wrong else wanted)


def test_repeats_and_boundaries():
    data = _packet(4095, 0, 0)
    assert _rx(_samples(data, gap=1000) * 4) == _reading(4095, 0, 0) * 4
    # Finish immediately after the last high. One result can still be
    # pending from the last service interval when the final gap begins.
    a = _samples(_packet(0, 1, 3))
    b = _samples(_packet(2049, 2, 2), gap=0)
    assert _rx(a + b) == _reading(0, 1, 3) + _reading(2049, 2, 2)
    assert _rx(_samples(data, gap=999) + _samples(data)) == []
    assert _rx(bytearray(8700)) == []


def test_fields_and_width_windows():
    for socket in range(8):
        samples, expected = bytearray(), []
        for action in range(4):
            ident = 257 * socket + 31 * action
            bits = _packet(ident, socket, action)
            delta = (-7, 7, -3, 4)[action]
            widths = {i: (74 if b == "1" else 140) + delta for i, b in enumerate(bits)}
            samples += _samples(bits, widths=widths)
            expected += _reading(ident, socket, action)
        assert _rx(samples) == expected


def test_reject_and_recover():
    bits = _packet(107, 6, 1)
    bad = [bits[:i] + str(1 - int(bits[i])) + bits[i+1:] for i in (0, 18, 19, 20)]
    # Compensate for flipping the fixed zero in the second parity lane.
    # Residue alone would accept this row.
    bad += [bits[:18] + "1" + bits[19] + str(1 - int(bits[20]))]
    bad += [bits[:-1], bits + "0"]
    for row in bad:
        assert _rx(_samples(row) + _samples(bits)) == _reading(107, 6, 1)
    for i in range(13, 18):
        corrupted = bits[:i] + str(1 - int(bits[i])) + bits[i+1:]
        assert _rx(_samples(corrupted)) == []
    for i, width in [(0, 65), (0, 82), (1, 132), (1, 148)]:
        assert _rx(_samples(bits, widths={i: width})) == []


if __name__ == "__main__":
    start = time.monotonic()
    for test in (test_send, test_receive, test_configuration, test_repeats_and_boundaries,
                 test_fields_and_width_windows, test_reject_and_recover):
        test()
        print(test.__name__, "passed", round(time.monotonic() - start, 2), "s")
