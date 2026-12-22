# SPDX-License-Identifier: Apache-2.0
"""Two instances. Only the sliced TD+ wire travels to the other instance."""
import argparse
from hashlib import sha256
import json

from bench import Probe
from live48 import DP
from mimic.sim import Sim
from receive_udp import ReceiveUDP
from relay import TD, prepare
from reverse_trial import DEFAULT, ReverseTrial
from traffic import RD


def configurator(sim):
    """Hash every bus operation. Prohibit any access after arming."""
    plan = sim.model._plan
    h = sha256()

    def observe(bus):
        h.update((repr(bus) + "\n").encode("ascii"))
        return plan(bus)

    def block(bus):
        assert bus is None, "host access while the report is in flight"
        return plan(bus)

    sim.model._plan = observe

    def switch(active):
        sim.model._plan = block if active else plan
        return h.hexdigest()
    return switch


def send(sim, report, usb_fault=None):
    probe = Probe(report, fault=usb_fault)
    wave = bytearray()
    for _ in range(4032):
        oe, out = sim.model.pads_oe, sim.model.pads_out
        pads = probe.sample(oe, out)
        wave.append((out & oe) >> TD & 1)
        sim.model.step(pads)
    return probe, bytes(wave)


def sample(wave, *, start=548, phase=0, ppm=0):
    """Resample raw TD+ at both receiver edges, without decoding a bit.

    The input is a sample-and-hold waveform, one level per TX cycle.
    Put the first RX falling edge 548 clocks after transmission starts,
    plus phase/24 clocks and one half-step of 1/48 to avoid exact ties.
    The lead-in preserves the first 30 clocks of idle before preamble.
    For a positive ppm the receiving clock is faster.
    """
    ratio = 1_000_000 + ppm
    numerator = (48 * start + phase * 2 + 1) * ratio
    while True:
        index = numerator // (48 * ratio)
        yield (wave[index] << RD) if 0 <= index < len(wave) else 0
        numerator += 24_000_000


def deliver(sim, port, switch, report, samples, *, mode, raw, phase=0, toggle=0):
    # USB peer and response checker only. The Manchester generator in
    # ReverseTrial is deliberately unused. Both RX inputs come from samples.
    trial = ReverseTrial(report, mode=mode, phase=phase, toggle=toggle, raw=b"")
    trial.raw = raw
    trial.events = []
    ready = []
    for cycle in range(trial.cycles):
        us = trial.pads(sim.model.pads_out, sim.model.pads_oe)
        mid = next(samples)
        sim.model.step(us | next(samples), mid=mid)
        if not ready and sim.model.core.irq & 64:
            ready.append(cycle + 1)
    switch(False)
    assert len(ready) == int(trial.valid), ready
    result = trial.check(port)
    result.update(published_after_rx_clocks=ready, pin_sha256=sha256(trial.wire).hexdigest())
    return result


def transfer(choose, *, fault=None, phase=0, ppm=0):
    if fault not in (None, "usb", "wire", "disconnect"):
        raise ValueError("unknown fault")
    if not 0 <= phase < 24 or not -1000 <= ppm <= 1000:
        raise ValueError("phase 0..23, frequency offset -1000..1000")
    tx, rx = Sim(), Sim()
    tx.pads_in = rx.pads_in = 1 << DP
    gate_tx, gate_rx = configurator(tx), configurator(rx)
    prepare(tx.host)
    port = ReceiveUDP(rx.host)
    rx.run(24)
    launch = gate_tx(True), gate_rx(True)
    # Only now is the stimulus known. It never goes into a bus write.
    report = bytes(choose())
    if len(report) != 8:
        raise ValueError("give eight bytes")
    usb_fault = "crc" if fault == "usb" else None
    probe, wave = send(tx, report, usb_fault)
    mode = {None: "good", "wire": "payload", "usb": "none", "disconnect": "none"}[fault]
    if fault == "wire":
        # Reverse both halves of one Manchester data bit, in the first
        # complemented word. Preserve the number of symbols and the FCS.
        k = (8 + 48) * 8 + 3
        wave = bytes(v ^ int((10*(t-probe.ether_start-1) + 5)//48 == k)
                     for t, v in enumerate(wave))
    if fault == "disconnect":
        wave = bytes(len(wave))
    # No decode/regeneration between the two chips. The link sees one bit.
    result = deliver(rx, port, gate_rx, report, sample(wave, phase=phase, ppm=ppm),
                     mode=mode, raw=b"", phase=phase)
    # Inspection only, after the downstream USB transaction has completed.
    assert probe.check(None if usb_fault else report)
    result.pop("Ethernet_frame_hex")
    result.update(setup_sha256=launch, source_hex=report.hex(), fault=fault,
                  tx_frame_hex=probe.raw[8:].hex() if probe.raw else None,
                  tx_enable=[probe.ether_start, probe.ether_end],
                  ack_enable_end=probe.usb_end,
                  overlap_clocks=max(0, probe.usb_end - probe.ether_start) if probe.raw else 0,
                  phase_24=phase, rx_offset_ppm=ppm, wire_sha256=sha256(wave).hexdigest())
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", nargs="?", default=DEFAULT.hex(), help="eight bytes in hex, or - for live entry")
    parser.add_argument("--fault", choices=["usb", "wire", "disconnect"])
    parser.add_argument("--phase", type=int, default=0)
    parser.add_argument("--ppm", type=int, default=0)
    args = parser.parse_args()

    def choose():
        text = input("Both chips armed. Enter 16 hex digits > ") if args.report == "-" else args.report
        return bytes.fromhex(text)

    print(json.dumps(transfer(choose, fault=args.fault, phase=args.phase, ppm=args.ppm), indent=2))
