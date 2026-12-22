# SPDX-License-Identifier: Apache-2.0
"""Export actual edge times, decoded packets and controls for the offline viewer."""
import argparse
from bisect import bisect_right
import json
from math import ceil
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.append(str(Path(__file__).resolve().parents[3]))
    from mimic import regs
    sys.path.append(str(Path(regs.__file__).resolve().parents[1] / "tests"))

from eth_10base_t import frame
from mimic import peers_usb as usb
from reverse_bench import Bench
from traffic import Case, DM, GO, HALF, MODES, PERIOD, RD, Traffic, compare


def _octets(bits):
    assert len(bits) % 8 == 0
    return bytes(sum(v << j for j, v in enumerate(bits[k:k+8]))
                 for k in range(0, len(bits), 8))


def _at(sample):
    """Rising edge that produced a given falling-edge sample."""
    return sample*PERIOD - HALF


def _changes(samples, driver):
    changes = [[0, samples[0]]]
    for n, (a, b) in enumerate(zip(samples, samples[1:]), 1):
        if a != b:
            # USB host changes on falling edges. Drive and release by
            # the chip take effect half a clock before observation.
            chip = driver == "tx" or (driver == "usb" and (a | b) & 4)
            changes.append([_at(n) if chip else n*PERIOD, b])
    return changes


def _usb_packets(wire, case):
    """Recover SYNC, stuffing, request, response and handshake from the pair."""
    token = usb.token("IN", case.addr, case.ep)
    wanted = [("IN", token), ("DATA0", usb.data("DATA0", case.payload)),
              ("ACK", usb.handshake("ACK")), ("IN", token), ("NAK", usb.handshake("NAK"))]
    i = 0
    for name, expected in wanted:
        while wire[i] & 3 == 2:
            i += 1
        chip = name in ("DATA0", "NAK")
        assert wire[i] == 1 + 4*chip
        se0 = next(k for k in range(i, len(wire)) if wire[k] & 3 == 0)
        stop = se0 + 12
        assert (se0-i) % 4 == 0 and se0 >= i+64
        syms = []
        for k in range(i, stop, 4):
            assert wire[k:k+4] == [wire[k]]*4
            assert bool(wire[k] & 4) == chip
            syms.append((wire[k] & 1, wire[k] >> 1 & 1))
        bits = usb.packet_bits(syms)
        assert bits == expected
        offset = HALF if chip else 0
        yield dict(lane="usb", source="chip" if chip else "peer", name=name,
                   start_ps=i*PERIOD-offset, end_ps=stop*PERIOD-offset,
                   eop_j_ps=(stop-4)*PERIOD-offset, span=[i, stop],
                   hex=_octets(bits).hex(), expected=_octets(expected).hex())
        i = stop
    assert all(v == 2 for v in wire[i:])


def _ethernet(lane, bits, expected, times):
    """Check all bytes including the preamble and the transmitted FCS."""
    raw = _octets(bits)
    assert raw == b"\x55"*7 + b"\xd5" + expected
    return dict(lane=lane, source="chip" if lane == "tx" else "peer",
                name="ICMP echo reply" if lane == "tx" else "ICMP echo request",
                start_ps=times[0], body_ps=times[1:3], end_ps=times[3],
                hex=raw[8:].hex(), expected=expected.hex())


def _rx_packet(traffic, rx, obs):
    # The frame boundaries are on the sender's time base. The event
    # list carries the actual jittered transitions, at 1 ps resolution.
    edge = [t for t, level in rx]
    bit = 100000 / (1 + traffic.case.ethernet_ppm / 1e6)
    times = traffic.rx_nominal_ps
    bits = []
    for i in range(8*(8+len(traffic.rx))):
        a, b = [rx[bisect_right(edge, times[0]+(i+q)*bit)-1][1] for q in (0.25, 0.75)]
        assert a ^ b == 1
        bits.append(b)
    packet = _ethernet("rx", bits, traffic.rx, times)
    assert obs.received == (bytes.fromhex(packet["hex"]), True)
    return packet


def _tx_packet(traffic, obs):
    first = obs.tx_span[0] + 7
    n = 8*(8+len(traffic.tx)+4)
    wire = obs.eth_wire
    bits = []
    for i in range(n):
        a, b = [wire[first + (24*i+q)//5] for q in (6, 18)]
        assert {a, b} == {5, 6}
        bits.append(b & 1)
    times = [_at(first + (24*k+2)//5) for k in (0, 64, n-32, n)]
    return _ethernet("tx", bits, frame(traffic.tx), times)


def _full(traffic, bench, obs, facts):
    case = traffic.case
    pins = bench.sim.inp[bench.start:bench.start+traffic.cycles]
    wire = [(p >> DM & 3) | (o & 4) for p, o in zip(pins, obs.usb_wire)]
    assert all((v if v & 4 else 2) == o for v, o in zip(wire, obs.usb_wire))
    signals = dict(usb=_changes(wire, "usb"), tx=_changes(obs.eth_wire, "tx"),
                   rx=[[0, 0]] + [list(e) for e in traffic.events],
                   go=_changes([p >> GO & 1 for p in pins], "go"))
    # The recorded rising-edge input must agree with the asynchronous edges.
    rx = signals["rx"]
    boundaries = [t for t, v in rx]
    for n, pin in enumerate(pins):
        j = bisect_right(boundaries, n*PERIOD+HALF)-1
        assert (pin >> RD & 1) == rx[j][1]
    packets = list(_usb_packets(wire, case))
    packets += [_rx_packet(traffic, rx, obs), _tx_packet(traffic, obs)]
    packets.sort(key=lambda p: p["start_ps"])
    tx = obs.tx_span[0] + 7
    facts.update(RX_body=[traffic.rx_begin, traffic.rx_end],
                 TX_body=[tx+ceil(64*4.8), tx+int((8+case.send_size)*8*4.8)],
                 TX_enable_ps=list(map(_at, obs.tx_span)),
                 USB_enable_ps=[list(map(_at, s)) for s in obs.spans],
                 host_accesses=0)
    return dict(period_ps=PERIOD, clocks=traffic.cycles, address=case.addr, endpoint=case.ep,
                report=case.payload.hex(), signals=signals, packets=packets, facts=facts,
                origin="First falling-edge sample after a direct-register load and 24 idle clocks. "
                       "Chip outputs change half a clock before observation. End times are exclusive.",
                encoding="Each row is [time_ps,value], held until the next row. USB bits 0,1 are "
                         "resolved D−,D+. TX bits 0,1 are positive,negative. Bit 2 on either pair "
                         "means chip drive. GO and both enables are active high. RX is sliced level. "
                         "No active-low control. RX boundaries are nominal, edges include jitter. "
                         "Ethernet hex includes FCS, omits preamble. USB hex starts with PID.")


def capture(report=Case().payload):
    """One complete simultaneous trace and five independent comparison runs."""
    case = Case(payload=bytes(report))
    group, checks = {}, {}
    for mode in MODES:
        traffic = Traffic(mode, case)
        bench = Bench(traffic.load, offer_words=None)
        bench.run(traffic)
        links = bench.finish()
        obs = group[mode] = traffic.check(links)
        facts = obs.record()
        facts["ACK"] = links.usb.acknowledged() if obs.spans else None
        if mode == "both":
            data = _full(traffic, bench, obs, facts)
        else:
            checks[mode] = facts
    compare(group)
    data["controls"] = checks
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-o", "--output", type=Path)
    args = parser.parse_args()
    result = json.dumps(capture(), separators=(",", ":"), ensure_ascii=False)
    if args.output:
        args.output.write_text(result+"\n", encoding="utf-8")
    else:
        print(result)
