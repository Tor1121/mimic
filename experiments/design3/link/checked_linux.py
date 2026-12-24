# SPDX-License-Identifier: Apache-2.0
"""From a USB report to an isolated Linux UDP socket and back to USB.

The return program checks the changing kernel IPv4 ID, IPv4 checksum and
nonzero UDP checksum on the chip. No SPI between arming and final status.
"""
import argparse
import json
from hashlib import sha256

from checked_udp import CheckedUDP
from direct import configurator, send
from eth_10base_t import frame
from linux_reply import line_samples, link, transform, udp_service
from live48 import DP
from mimic import regs as R
from mimic.sim import Sim
from relay import prepare
from reverse_trial import ReverseTrial

FAULTS = ("ip", "udp", "data", "disabled", "fcs")


def returned(body, fault):
    # Make an otherwise well-formed frame around every non-Ethernet fault.
    b = bytearray(body)
    if fault in ("ip", "udp", "data"):
        b[{"ip": 25, "udp": 41, "data": 59}[fault]] ^= 1
    elif fault == "disabled":
        b[40:42] = b"\x00\x00"
    raw = frame(bytes(b))
    if fault == "fcs":
        raw = raw[:-1] + bytes([raw[-1] ^ 1])
    assert (frame(raw[:-4]) == raw) == (fault != "fcs")
    return raw


def network(choose, *, phase=0, fault=None, fair=False):
    if fault is not None and fault not in FAULTS:
        raise ValueError("unknown fault")
    tx, rx = Sim(), Sim()
    tx.pads_in = rx.pads_in = 1 << DP
    tx_guard, rx_guard = configurator(tx), configurator(rx)
    prepare(tx.host)
    if fair:
        rx.host.page_fair()
        assert rx.bus.read(R.PAGE_ORDER) == 1
    port = CheckedUDP(rx.host)
    rx.run(24)
    setup = tx_guard(True), rx_guard(True)
    source = bytes(choose())
    if len(source) != 8:
        raise ValueError("give exactly eight report bytes")
    probe, _ = send(tx, source)
    assert probe.check(source)
    with link() as (tap, sock):
        incoming, reply, counts = udp_service(tap, sock, probe.raw[8:-4])
    assert incoming == source
    raw = returned(reply, fault)
    trial = ReverseTrial(transform(incoming), mode="payload" if fault else "good",
                         phase=phase, raw=b"", wait_for_report=12000)
    trial.raw = raw
    samples = line_samples(raw, phase)
    release = None
    for t in range(trial.cycles):
        usb = trial.pads(rx.model.pads_out, rx.model.pads_oe)
        mid = next(samples)
        rx.model.step(usb | next(samples), mid=mid)
        if release is None and rx.model.core.irq & 64:
            release = t + 1
    assert tx_guard(False) == setup[0] and rx_guard(False) == setup[1]
    status = port.status()
    assert status == dict(pending=False, data1=not fault, bad_frame_seen=bool(fault), retry=False), status
    assert (release is None) == bool(fault)
    assert not rx.bus.read(R.FDEBUG) & 0x0fff0fff
    result = trial.check_wire()
    result.update(phase=phase, fault=fault, status=status, fair=fair, setup_sha256=setup,
                  source_hex=source.hex(), socket_hex=incoming.hex(), kernel_reply_hex=reply.hex(),
                  kernel_udp_counters=counts, receiver_swaps=rx.model.swaps,
                  publication_clock=release, response_sha256=sha256(trial.wire).hexdigest(),
                  request_hex=probe.raw[8:].hex())
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("report", nargs="?", default="000004007fffffc0")
    p.add_argument("--fault", choices=FAULTS)
    p.add_argument("--fair", action="store_true")
    a = p.parse_args()
    print(json.dumps(network(lambda: bytes.fromhex(a.report), fault=a.fault, fair=a.fair), indent=2))
