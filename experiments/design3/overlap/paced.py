# SPDX-License-Identifier: Apache-2.0
"""Full-speed SOF and IN at 1 ms intervals, one reset, five service slots."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

# Use the request encoding from the opposite end of the experiment.
sys.path.append(str(Path(__file__).resolve().parents[1] / "report"))
from bench import _drive, sof_token
from checked_udp import CheckedUDP
from eth_10base_t import edges, frame
from live48 import DM
from mimic import peers_usb as usb, regs
from mimic.store import StoreHost
from sweep import FORMAT, J, clock, expect_usb
from traffic import HALF, RD
from udp_sweep import Cable
from udp_trial import CAPTURE, REPORT, datagram


def tick(bus):
    return len(bus.buf)//FORMAT.size


def send(bus, start, packet):
    """Match the host pair enabling at J, two clocks before the first K."""
    assert tick(bus) <= start
    bus.idle(start-tick(bus))
    levels = [2] + _drive(packet)
    assert levels[:3] == [2, 2, 1]
    for pair in levels:
        bus.buf.extend(clock(pair << DM, J))
    return start+2


def ethernet(record, start, packet, n):
    """Overlay the independent sliced receive input, keeping the USB pins."""
    stream = iter(edges(packet, start=504.7, ppm=(-100, 100)[n%2], jitter=5, seed=71+n))
    event = next(stream)
    level = t = 0
    for k in range(start, start+3000):
        base = k*FORMAT.size
        assert record[base+4] == 0
        record[base+4] = 1  # separate falling-edge input
        for offset in (2, 0):
            while event and round(1000*event[0]) < t:
                _, level = event
                event = next(stream, None)
            record[base+offset] |= level << RD
            t += HALF
    assert not event and level == 0


def traffic(bus, ack_gap):
    start = tick(bus)
    first = 47660
    token = usb.token("IN", 11, 1)
    new = bytes.fromhex("7fc3ff018000a601")
    plans = [None, ("DATA0", REPORT, False), ("DATA0", REPORT, True),
             ("DATA1", new, True), None]
    results = []
    for i, offer in enumerate(plans):
        frame_no = (2046+i) % 2048
        target = start + first + i*48000
        sof = send(bus, target, sof_token(frame_no))
        poll = send(bus, target+323, token)
        eop = tick(bus)-4  # first J clock after SE0
        pid = offer[0] if offer else "NAK"
        packet = usb.data(pid, offer[1]) if offer else usb.handshake("NAK")
        gap, lead = (12, 3) if offer else (11, 2)
        response = tick(bus) + gap + lead
        assert 8 <= response-eop <= 26
        expect_usb(bus, packet, gap, lead)
        if i < 2:
            # Leave clear of preamble and FCS on both overlapping frames.
            arrival = target - 200
            assert arrival+334 < response < tick(bus) < arrival+2630
        ack = None
        if offer and offer[2]:
            end = tick(bus)-4
            ack = send(bus, end+ack_gap-2, usb.handshake("ACK")) - start
        results.append(dict(frame=frame_no, sof=sof-start, poll=poll-start, reply=pid,
                            start=response-start, delay=response-eop, ack=ack))
    assert all(b[k]-a[k] == 48000
               for a, b in zip(results, results[1:]) for k in ("sof", "poll"))
    bus.idle(512)
    silent = tick(bus)-start
    # First offer still arriving at the first IN. A different, correct
    # Ethernet frame during DATA0 must not replace the unacknowledged
    # bytes. The third frame arrives well after the successful retry.
    ethernet(bus.buf, start+first-200, CAPTURE, 0)
    other = frame(datagram(bytes(8), 0xb6bc))
    ethernet(bus.buf, start+first+48000-200, other, 1)
    ethernet(bus.buf, start+first+3*48000-14000, frame(datagram(new, 0x94ba)), 2)
    assert not any(f & 6 for f in bus.buf[start*FORMAT.size+4::FORMAT.size])
    return dict(clocks=silent, offered=[REPORT.hex(), new.hex()], polls=results)


def run(exe, ack_gap=17):
    bus = Cable(J)
    CheckedUDP(StoreHost(bus), address=11)
    bus.idle(24)
    receipt = traffic(bus, ack_gap)
    bus.check(regs.IRQ, 0)          # two ACKs, back to DATA0
    bus.check(regs.FLEVEL, 1 << 24)
    bus.check(regs.FDEBUG, 3 << regs.FDEBUG_WDT_LSB)
    result = subprocess.run([exe], input=bytes(bus.buf), stdout=subprocess.PIPE)
    text = result.stdout.decode().strip()
    if result.returncode or text != f"{tick(bus)} clocks identical":
        raise RuntimeError(text)
    receipt.update(replayed=tick(bus), sha256=sha256(bus.buf).hexdigest())
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sim", default=os.environ.get("REPLAY_SIM"))
    parser.add_argument("--ack-gap", type=int, default=17, choices=range(8, 27),
                        help="first J of DATA EOP to first K of ACK, clocks")
    args = parser.parse_args()
    if not args.sim:
        parser.error("set REPLAY_SIM or pass --sim")
    print(json.dumps(run(args.sim, args.ack_gap), indent=2))
