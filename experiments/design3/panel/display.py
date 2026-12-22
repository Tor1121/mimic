# SPDX-License-Identifier: Apache-2.0
"""Two independent chips coupled only by measured line levels."""
from direct import DP, configurator, prepare, sample, send
from matrix import install
from mimic.sim import Sim
from panel_decode import decode, expected, read_tile, PERIOD


def damage(levels, preamble, stream=False):
    # Reverse both halves of one data symbol, in the first mirror.
    # Keep length, transitions within the bit, and transmitted FCS.
    k = (8 + 48 + 8*int(stream))*8 + 3
    return bytes(v ^ int((10*(t-preamble-1)+5)//48 == k) for t,v in enumerate(levels))


def scan(sim, levels, scans, *, phase=0, ppm=0):
    wire = sample(levels, start=0, phase=phase, ppm=ppm)
    m = sim.model
    result = []
    for _ in range(scans*PERIOD):
        mid = next(wire)
        m.step(next(wire), mid=mid)
        result.append((m.pads_out, m.pads_oe))
    return result


def one(choose, mode="both", *, fault=None, phase=0, ppm=0):
    if fault not in (None, "usb", "wire", "cut"):
        raise ValueError(fault)
    tx, rx = Sim(), Sim()
    tx.pads_in = 1 << DP
    gate_tx, gate_rx = configurator(tx), configurator(rx)
    prepare(tx.host)
    install(rx.host, mode)
    setup = gate_tx(True), gate_rx(True)
    data = bytes(choose())
    if len(data) != 8:
        raise ValueError("expected eight bytes")
    probe, wave = send(tx, data, "crc" if fault == "usb" else None)
    probe.check(None if fault == "usb" else data)
    if fault == "wire":
        wave = damage(wave, probe.ether_start)
    if fault == "cut":
        wave = wave[:probe.ether_start+1800]
    result = decode(scan(rx, wave, 2, phase=phase, ppm=ppm))
    first, last = [s["pixels"] for s in result["scans"]]
    target = bytes(8) if fault else data
    assert first == expected(bytes(8))
    assert last == expected(target, mode)
    if mode == "both":
        assert read_tile(last) == target
    result.update(data=data.hex(), read=read_tile(last).hex(), setup_sha256=setup,
                  differences=sum(x != y for x,y in zip(last, expected(target))))
    return result
