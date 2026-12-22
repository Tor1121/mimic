# SPDX-License-Identifier: Apache-2.0
"""Two Mimic instances, Ethernet in, USB in between, Ethernet out.

Connect all logic levels before advancing either instance by a clock. A
single deliberate break on the device's receive path drops the first ACK.
Feed one unmodified TD+ waveform back to the receiver to check isolation.
"""
import argparse
from hashlib import sha256
import json

from bench import Probe
from checked_udp import CheckedUDP
from direct import configurator, sample
from eth_10base_t import edges, frame
from mimic import regs
from mimic.sim import Sim
from relay import DP, DM, TD
from repeat import arm
from traffic import HALF, RD
from udp_trial import datagram

PAIR = 3 << DM
J = 1 << DP
FIRST = 47_660
PERIOD = 48_000
WINDOW = 4_608
# The output is already idle after WINDOW. Allow the last page
# transfers for the next SOF before reading the armed state.
REARM = 2_048
TOTAL = FIRST + 4 * PERIOD + WINDOW + REARM
EXAMPLES = ("7fc3ff018000a601", "abffffffffffffcd")


def sliced(raw, index):
    """Unrelated Ethernet source, sampled on both receiver edges."""
    source = iter(edges(raw, start=504.7, ppm=(-100, 100)[index], jitter=5, seed=71+index))
    event = next(source)
    level = 0
    for t in range(0, 6000 * HALF, HALF):
        while event and round(1000 * event[0]) < t:
            _, level = event
            event = next(source, None)
        yield level << RD
    assert not event and not level


def connect(device, host, frames, lose):
    """No packet inspection, payload forwarding or bus calls."""
    d, h = device.model, host.model
    network = {
        FIRST - 200: sliced(frames[0], 0),
        FIRST + 4 * PERIOD - 14_000: sliced(frames[1], 1)
    }
    net = iter(())
    drive, levels, sent, signal, td_plus = (bytearray() for _ in range(5))
    missed = []
    replies = 0
    dropping = pending = False
    rx = bytearray()
    for t in range(TOTAL):
        if t in network:
            net = network[t]
        if t == FIRST + 3 * PERIOD - 14_000:
            # Replay one raw, sampled positive Ethernet wire after
            # DATA0 is acknowledged. No regeneration of bits or CRC.
            start = FIRST + PERIOD
            bounce = bytes(td_plus[start:start + WINDOW])
            net = sample(bounce, start=0, phase=7, ppm=100)
        mid = next(net, 0)
        rd = next(net, 0)
        do, ho = d.pads_oe, h.pads_oe
        assert do in (0, PAIR) and ho in (0, PAIR, 3 << TD, PAIR | (3 << TD))
        assert not do & ho
        pair = d.pads_out & PAIR if do else h.pads_out & PAIR if ho & PAIR else J
        if sent and sent[-1] and not do:
            replies += 1
            pending = lose and replies == 2
        if pending and ho & PAIR:
            pending, dropping = False, True
        if not ho & PAIR:
            dropping = False
        seen = J if dropping else pair
        if dropping:
            missed.append(t)
        drive.append(ho)
        levels.append(h.pads_out & 255)
        sent.append(do)
        signal.append(pair)
        td_plus.append((h.pads_out & ho) >> TD & 1)
        rx.extend((mid, rd))
        d.step(seen | rd, mid=seen | mid)
        h.step(pair)
    return drive, levels, sent, signal, missed, bounce, rx


def inspect(recording, reports, lose):
    """Check all five transactions after the wires have gone quiet."""
    drive, levels, sent, signal, missed, bounce, rx = recording
    first, last = reports
    offers = [None, first, first if lose else None, None, last]
    ack_drop = []
    packets, rows = [], []
    for i, data in enumerate(offers):
        pid = "DATA1" if i == 4 else "DATA0"
        frame_number = (2046 + i) % 2048
        # The sender drives K 19 or 17 records after it was given J.
        # Both chips sample before either steps. The host therefore
        # observes that output on the next receiving edge.
        gap = 20 if data is not None else 18
        lead = 3 if data is not None else 2
        probe = Probe(data or bytes(8), pid=pid, gap=gap, repeat=True, frame_number=frame_number,
                      fault="nak" if data is None else None)
        start = FIRST + i * PERIOD
        prev = 0 if not i else start - PERIOD + WINDOW
        assert not any(drive[prev:start]) and not any(sent[prev:start])
        for t in range(start, start + WINDOW):
            pair = probe.sample(drive[t], levels[t]) & PAIR
            assert pair == signal[t], (i, t, pair, signal[t])
        assert probe.sof_start == 0
        assert probe.check(data, duplicate=lose and i == 2)
        begin = start + probe.start
        assert [t for t in range(start, start + WINDOW) if sent[t]] == list(
            range(begin - lead, begin + len(probe.answer)))
        row = dict(frame=frame_number, sof_K=start + 2, in_K=start + probe.token_start + 2,
                   response_K=begin, reply=pid if data is not None else "NAK", response_gap=gap)
        if data is not None:
            row["data"] = data.hex()
            row["ack_K"] = start + probe.ack_start
            row["ack_gap"] = probe.ack_gap
            assert probe.ack_gap == (18 if lose and i == 2 else 19)
            if i == 1 and lose:
                ack_drop = list(range(row["ack_K"] - 1, start + probe.usb_end))
            if probe.raw:
                packets.append(probe.raw[8:])
                row["ethernet_enable"] = [start + probe.ether_start, start + probe.ether_end]
                row["both_enabled"] = [start + probe.ether_start, start + probe.usb_end]
                assert 62 <= probe.usb_end - probe.ether_start <= 65
        rows.append(row)
    assert missed == ack_drop
    assert len(packets) == 2 and any(bounce)
    assert not any(drive[-REARM:]) and not any(sent[-REARM:])
    assert all(pair == J for pair in signal[-REARM:])
    assert all(b[k] - a[k] == PERIOD for a, b in zip(rows, rows[1:]) for k in ("sof_K", "in_K"))
    return dict(clocks=TOTAL, transactions=rows, dropped_ack_clocks=len(missed),
                ethernet_out=[raw.hex() for raw in packets],
                usb_pair_sha256=sha256(signal).hexdigest(), rd_edges_sha256=sha256(rx).hexdigest(),
                reflected_td_plus_sha256=sha256(bounce).hexdigest())


def transfer(choose, lose=True):
    device, host = Sim(), Sim()
    device.pads_in = host.pads_in = J
    gates = [configurator(sim) for sim in (device, host)]
    CheckedUDP(device.host, address=11)
    device.run(24)
    arm(host.host, cadence="sof", first_frame=2046, ack_retry=True, early_grant=True)
    startup = [switch(True) for switch in gates]
    reports = tuple(bytes(report) for report in choose())
    if len(reports) != 2 or any(len(report) != 8 for report in reports):
        raise ValueError("choose two eight-byte reports")
    frames = [frame(datagram(data, ident)) for data, ident in zip(reports, (0x6ce7, 0x94ba))]
    recording = connect(device, host, frames, lose)
    result = inspect(recording, reports, lose)
    for switch in gates:
        switch(False)
    assert not host.bus.read(regs.IRQ)
    assert not host.bus.read(regs.PAGE_LOAD)
    assert host.bus.read(regs.FLEVEL) == 3 << 16  # SOF and both legal DATA headers
    # The rejected reflected frame must leave the error marker set.
    # The second delivered DATA has returned the sender to DATA0.
    assert device.bus.read(regs.IRQ) == 0x80
    assert device.bus.read(regs.FLEVEL) == 1 << 24
    result.update(setup_sha256=startup, ethernet_in=[raw.hex() for raw in frames])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", nargs="*", help="two reports in hex, or - to enter after arming")
    parser.add_argument("--no-loss", action="store_true")
    args = parser.parse_args()

    def choose():
        words = (input("Both chips armed. Enter 16 hex digits twice > ").split()
                 if args.reports == ["-"] else args.reports or EXAMPLES)
        return map(bytes.fromhex, words)

    print(json.dumps(transfer(choose, not args.no_loss), indent=2))
