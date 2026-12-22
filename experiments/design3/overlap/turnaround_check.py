# SPDX-License-Identifier: Apache-2.0
"""Independent 48 MHz pin expectations for the default and timed receivers."""
import argparse
from fractions import Fraction
from hashlib import sha256
import json
from math import ceil
import os
import subprocess

from checked_udp import CheckedUDP
from live48 import DM
from mimic import peers_usb as usb, regs
from mimic.store import StoreHost
from paced import tick, traffic
from sweep import FORMAT, J, clock, expect_usb, send_usb
from turnaround import TimedUDP
from udp_sweep import Cable, incoming
from udp_trial import CAPTURE, REPORT


TOKEN = usb.token("IN", 44, 1)
NAK = usb.handshake("NAK")
ACK = usb.handshake("ACK")
FIRST = 1 << 24               # SM3 still has the first comparison constant


def setup(driver, address=44, endpoint=1):
    bus = Cable(J)
    driver(StoreHost(bus), address=address, endpoint=endpoint)
    bus.idle(24)
    return bus


def send(bus, packet, launch, ppm=0, *, eop_ns=None, motion=0):
    """Launch K at rational time, quantize each boundary separately.

    Integer times use the direct replay convention, input just before
    that clock edge. Other times are first visible at the next edge.
    """
    symbols = usb.symbols(packet)
    assert symbols[0] == (1, 0) and symbols[-3:] == [(0, 0), (0, 0), (0, 1)]
    period = Fraction(4_000_000, 1_000_000+ppm)
    # Later transitions can differ from the first by twice the jitter.
    times = [launch] + [launch+i*period+motion for i in range(1, len(symbols)+1)]
    if eop_ns is not None:
        # One uninterrupted SE0 pulse. Keep one bit of J afterward.
        times[-2] = times[-4] + Fraction(eop_ns*48, 1000)
        times[-1] = times[-2] + period
    assert tick(bus) <= ceil(launch)
    bus.idle(ceil(launch) - tick(bus))
    for (m, p), a, b in zip(symbols, times, times[1:]):
        bus.buf.extend(clock((m+2*p) << DM, J)*(ceil(b)-ceil(a)))
    assert tick(bus) == ceil(times[-1])
    return ceil(launch), times[-2]


def empty(bus, token, first, delay=17):
    # Cadence is set by the first observed K. No phase recovery later.
    bits = len(usb.symbols(token))-1
    reply = first + 4*bits + delay
    gap = reply - 2 - tick(bus)
    assert gap >= 0
    expect_usb(bus, NAK, gap)


def after_nak(driver, *, control=False):
    """Closest consecutive INs are bus stress, separate from SOF service."""
    bus = setup(driver)
    # Launch time in hundredths of a clock from the NAK's SE0-to-J edge.
    # The final field gives the expected offset for the original program.
    plans = [(800, 0, 44, None), (900, 0, 44, 18), (1000, 0, 44, 17),
             (804, 500, 44, None), (904, 500, 44, 17), (1000, 0, 45, None)]
    if control:
        plans = [(804, 500, 44, 17)]  # require NAK with the old program
    if driver is TimedUDP:
        plans += [(804, -500, 44, 17), (804, 500, 45, None)]
    results = []
    for when, ppm, addr, old in plans:
        send_usb(bus, TOKEN)
        expect_usb(bus, NAK, 11)
        base = tick(bus) - 4
        token = usb.token("IN", addr, 1)
        first, end = send(bus, token, base+Fraction(when, 100), ppm)
        delay = 17 if driver is TimedUDP and addr == 44 else old
        if delay is not None:
            empty(bus, token, first, delay)
        bus.idle(130)
        results.append([when, ppm, addr, first-base, ceil(end)-base, delay])
    return bus, results


def line_edges(address, endpoint):
    """Exercise opposite phase, rate, jitter and SE0 limits together."""
    bus = setup(TimedUDP, address, endpoint)
    token = usb.token("IN", address, endpoint)
    cases = []
    for phase, ppm, ns, shift in [(99, -500, 175, 1), (1, 500, 160, -1)]:
        base = tick(bus)
        first, end = send(bus, token, base+Fraction(phase, 100), ppm,
                          eop_ns=ns, motion=Fraction(shift, 5))
        empty(bus, token, first)
        bus.idle(24)
        cases.append([phase, ppm, ns, ceil(end)-base])
    bus.check(regs.IRQ, 0)
    bus.check(regs.FLEVEL, FIRST)
    return bus, cases


def after_data(driver, *, edges=False):
    """ACK or silence following a verified report, then prove the toggle."""
    bus = setup(driver)
    # A local host waits two to 7.5 bit times. The longer delays
    # model the signal arriving through a longer path or arriving too late.
    plans = [("short", 8, 500), ("long", 30, 0), ("path", 64, 0),
             ("late", 69, 0), ("wrong", 19, 0), ("silence", None, 0)]
    if edges:
        plans = [("path", 65, 0), ("narrow", Fraction(69001, 1000), 500),
                 ("short", Fraction(8_000_000, 999500), -500),
                 ("long", Fraction(30_000_000, 1000500), 500)]
    pid = 0
    results = []
    for i, (label, gap, ppm) in enumerate(plans):
        receive = label in ("short", "long") or (label == "path" and driver is TimedUDP)
        incoming(bus, CAPTURE, i)
        bus.check(regs.IRQ, 64 | pid << 1)
        bus.check(regs.FLEVEL, FIRST | (7 << 16))
        data = usb.data("DATA%d" % pid, REPORT)
        send_usb(bus, TOKEN)
        expect_usb(bus, data, 12, 3)
        base = tick(bus) - 4
        if gap is not None:
            ack = NAK if label == "wrong" else ACK
            width = {"short": 175, "long": 160}.get(label) if edges else None
            _, end = send(bus, ack, base+gap, ppm, eop_ns=width)
        if receive:
            # A fresh poll after a correct ACK sees no other report.
            first, _ = send(bus, TOKEN, end + Fraction(8_000_000, 1_000_000+ppm), ppm)
            empty(bus, TOKEN, first)
        elif gap is None and driver is TimedUDP:
            # New transaction after waiting the full 18 bits for a response.
            first, _ = send(bus, TOKEN, base + Fraction(7204, 100))
            empty(bus, TOKEN, first)
        bus.idle(1800)
        if not receive:
            # NAK, silence and late ACK must preserve all bytes and PID.
            bus.check(regs.IRQ, 64 | 16 | pid << 1)
            bus.check(regs.FLEVEL, FIRST | (7 << 16))
            send_usb(bus, TOKEN)
            expect_usb(bus, data, 12, 3)
            bus.idle(12)
            send_usb(bus, ACK)
            bus.idle(320)
        pid ^= 1
        bus.check(regs.IRQ, pid << 1)
        bus.check(regs.FLEVEL, FIRST)
        results.append([label, str(gap) if isinstance(gap, Fraction) else gap,
                        ppm, "accepted" if receive else "retry"])
    return bus, results


def at_cut(driver):
    return after_data(driver, edges=True)


def paced(driver):
    bus = setup(driver, 11)
    result = traffic(bus, 19)
    bus.check(regs.IRQ, 0)
    bus.check(regs.FLEVEL, FIRST)
    bus.check(regs.FDEBUG, 3 << regs.FDEBUG_WDT_LSB)
    return bus, result


def check(exe, trace, *, control=False):
    bus, cases = trace
    run = subprocess.run([exe], input=bytes(bus.buf), stdout=subprocess.PIPE)
    message = run.stdout.decode().strip()
    clocks = tick(bus)
    if control:
        assert run.returncode == 1 and "clock 6644:" in message and "enables 0x00" in message, message
    else:
        assert run.returncode == 0 and message == f"{clocks} clocks identical", message
    return dict(clocks=clocks, sha256=sha256(bus.buf).hexdigest(), result=message, cases=cases)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sim", default=os.environ.get("REPLAY_SIM"))
    parser.add_argument("--only", choices=["nak", "ack", "cut", "paced", "edges"])
    args = parser.parse_args()
    if not args.sim:
        parser.error("set REPLAY_SIM or pass --sim")
    if args.only in (None, "edges"):
        for n, pair in enumerate(((44, 1), (127, 15), (125, 15))):
            assert len(usb.symbols(usb.token("IN", *pair))) == 35+n
            print("edges", n, json.dumps(check(args.sim, line_edges(*pair))), flush=True)
    for name, make in (("nak", after_nak), ("ack", after_data), ("cut", at_cut),
                       ("paced", paced)):
        if args.only not in (None, name):
            continue
        for driver in (CheckedUDP, TimedUDP):
            print(name, driver.__name__, json.dumps(check(args.sim, make(driver))), flush=True)
        if name == "nak":
            trial = after_nak(CheckedUDP, control=True)
            print(name, "negative", json.dumps(check(args.sim, trial, control=True)), flush=True)
