# SPDX-License-Identifier: Apache-2.0
"""A USB device, the report relay and an Ethernet receiver on three chips.

Two bidirectional pads connect the source and relay, with idle J bias.
One sliced TD+ level goes into the receiver. Neither downstream model
receives a register operation after arming until all transfers finish.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import mimic
from mimic import peers_usb as usb
from mimic.asm import assemble
from mimic.drivers.usb_device import UsbDevice
from mimic.sim import Sim

from bench import Probe, Traffic, _drive
from direct import configurator, deliver, sample
from receive_udp import ReceiveUDP
from relay import DM, DP, TD, prepare
from repeat import arm


PAIR = 3 << DM
IDLE = 1 << DP


def sender(host):
    source = Path(mimic.__file__).parent.parent / "examples" / "usb_device.pio"
    device = UsbDevice(host, assemble(source.read_text()), dp=DP, addr=11, clk_hz=48_000_000,
                       full_speed=True, interrupt_in=1)
    return device.interrupt


def connect(source, relay, sof):
    """Run physical levels only. No access to report bytes or packet decoder."""
    copper = bytearray()
    raw = []
    for t in range(53_000 if sof else 4032):
        s, r = source.model, relay.model
        so, ro = s.pads_oe, r.pads_oe
        assert so in (0, PAIR) and ro & PAIR in (0, PAIR)
        assert not so & ro, "USB bus contention"
        pair = s.pads_out & PAIR if so else r.pads_out & PAIR if ro & PAIR else IDLE
        copper.append((r.pads_out & ro) >> TD & 1)
        raw.append((ro, r.pads_out, so, s.pads_out, pair))
        # Compute both inputs before either rising edge.
        s.step(pair)
        r.step(pair | int(not sof and t < 4))
    return bytes(copper), raw


def observe(raw, report, fault, sof):
    """Decode the upstream USB bus only after downstream transfer."""
    dev = [t for t, (_, _, oe, _, _) in enumerate(raw) if oe]
    assert dev == list(range(dev[0], dev[-1] + 1))
    token_end = max(t for t in range(dev[0]) if raw[t][0] & PAIR) + 1
    gap = dev[0] + 1 - (token_end - 4)
    assert 8 <= gap <= 30
    pid = "DATA1" if fault == "toggle" else "DATA0"
    actual = [(raw[t][3] & PAIR) >> DM for t in dev]
    expected = usb.handshake("NAK") if fault == "nak" else usb.data(pid, report)
    assert actual == _drive(expected)
    probe = Probe(report, gap=gap, repeat=sof, frame_number=2047 if sof else None, fault=fault)
    h = sha256()
    for ro, out, so, _, pair in raw:
        assert probe.sample(ro, out) & PAIR == pair
        h.update(bytes((pair, ro & PAIR, so)))
    assert probe.check(None if fault else report)
    return dict(usb_input_sha256=h.hexdigest(), source_gap=gap,
                source_response="NAK" if fault == "nak" else pid,
                source_enable=[dev[0], dev[-1] + 1], first_ack=probe.ack_start,
                ethernet_enable=[probe.ether_start, probe.ether_end],
                ethernet_hex=probe.raw[8:].hex() if probe.raw else None)


def transfer(choose, *, fault=None, phase=0, ppm=0, sof=False):
    if fault not in (None, "nak", "toggle", "disconnect"):
        raise ValueError("unexpected fault")
    if not 0 <= phase < 24 or not -1000 <= ppm <= 1000:
        raise ValueError("phase 0..23, frequency offset -1000..1000")
    source, relay, sink = Sim(), Sim(), Sim()
    source.pads_in = relay.pads_in = sink.pads_in = IDLE
    gates = [configurator(s) for s in (source, relay, sink)]
    interrupt = sender(source.host)
    if sof:
        arm(relay.host, cadence="sof", first_frame=2047)
    else:
        prepare(relay.host)
    port = ReceiveUDP(sink.host, format="udp_repeat" if sof else "udp")
    sink.run(24)
    setup = [gate(i != 0) for i, gate in enumerate(gates)]
    # The sender alone receives a new report. Neither other bus may run.
    report = bytes(choose())
    if len(report) != 8:
        raise ValueError("give eight bytes")
    source.host.bus = service = Traffic(source.host.bus)
    if fault != "nak":
        interrupt.queue(report, pid="DATA1" if fault == "toggle" else "DATA0")
    assert service.reads == 0 and service.writes == (0 if fault == "nak" else 9)
    gates[0](True)
    wire, raw = connect(source, relay, sof)
    if fault == "disconnect":
        wire = bytes(len(wire))
    # The receiver uses 30 clocks of lead-in before actual carrier.
    # The report is available only to the checking USB peer.
    first = next((t for t, line in enumerate(wire) if line), 548)
    result = deliver(sink, port, gates[2], report,
                     sample(wire, start=first-30, phase=phase, ppm=ppm),
                     mode="none" if fault else "good", raw=b"", phase=phase)
    result.pop("Ethernet_frame_hex")
    source_fault = fault if fault in ("nak", "toggle") else None
    result.update(observe(raw, report, source_fault, sof))
    result.update(setup_sha256=setup, source_writes=service.writes, source_hex=report.hex(),
                  phase_24=phase, rx_offset_ppm=ppm, frame=2047 if sof else None,
                  td_plus_sha256=sha256(wire).hexdigest(), fault=fault)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", nargs="?", default="7fc3ff018000a601",
                        help="eight bytes in hex or - for live entry")
    parser.add_argument("--fault", choices=["nak", "toggle", "disconnect"])
    parser.add_argument("--phase", type=int, default=0)
    parser.add_argument("--ppm", type=int, default=0)
    parser.add_argument("--sof", action="store_true")
    args = parser.parse_args()

    def choose():
        value = input("All chips configured. Enter 16 hex digits > ") if args.report == "-" else args.report
        return bytes.fromhex(value)

    print(json.dumps(transfer(choose, fault=args.fault, phase=args.phase, ppm=args.ppm, sof=args.sof), indent=2))
