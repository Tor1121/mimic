# SPDX-License-Identifier: Apache-2.0
"""Observe simultaneous traffic or a checked Ethernet report returned over USB."""
import argparse
from pathlib import Path
import json
import sys

if __name__ == "__main__":
    repo = Path(__file__).resolve().parents[3]
    sys.path.extend(str(p) for p in (repo, repo / "sw"))
    from mimic import regs
    from mimic.store import StoreHost
    if not hasattr(StoreHost, "manchester_rx_clock"):
        raise SystemExit("Stage the chip first (experiments/design3/README.md), "
                         "then set PYTHONPATH to its sw directory.")
    sys.path.append(str(Path(regs.__file__).resolve().parents[1] / "tests"))

from checked_udp import CheckedUDP
from filtered import Filtered
from filtered_trial import baseline, reject, retarget, validate
from retry_trial import RetryTrial
from udp_trial import REPORT, packet_group
from reverse_bench import Bench
from reverse_trial import DEFAULT, ReverseTrial
from traffic import Case, DM, GO, HALF, PAIR, PERIOD, TD, TX_PAIR, Traffic


def simultaneous(report, vcd=None):
    traffic = Traffic("both", Case(payload=report))
    bench = Bench(traffic.load, capture=bool(vcd), offer_words=None)
    bench.run(traffic)
    result = traffic.check(bench.finish()).record()
    if vcd:
        write_vcd(vcd, bench, [traffic])
    result.update(USB_report_hex=report.hex(), USB_replies=["DATA0", "NAK"],
                  RX_body=[traffic.rx_begin, traffic.rx_end])
    return result


def transfer(report, vcd=None, *, checked=False):
    fmt = "udp_repeat"
    bench = (Bench(CheckedUDP, capture=bool(vcd)) if checked
             else Bench(Filtered, format=fmt, capture=bool(vcd)))
    # The setup above cannot see either of these two reports.
    changed = bytes(b ^ 0x55 for b in report)
    if checked:
        peers = list(packet_group(report, changed))
        damage = "bad UDP checksum, good FCS"
    else:
        wrong_port = retarget(baseline(fmt), 36)
        validate(wrong_port)
        peers = [RetryTrial(report, ("missing",), format=fmt, distract=True),
                 reject(wrong_port, toggle=1), ReverseTrial(changed, toggle=1, format=fmt)]
        damage = "other UDP port"
    phases = []
    for use, peer in zip(("missing ACK", damage, "new report"), peers):
        start = bench.clocks
        bench.run(peer)
        check = peer.check_wire()
        phases.append(dict(start=start, input=use, USB_replies=check["USB_replies"],
                           report=check["USB_report_hex"], PID=check["USB_PID"],
                           USB_enable=[(start+a, start+b) for a, b in check["USB_enable"]]))
    assert [k for _, k, _ in bench.published] == [0, 0, 1]
    assert [r for _, _, r in bench.published] == [False, True, False]
    clocks = bench.clocks
    status = bench.finish().status()
    assert status == dict(pending=False, data1=False, bad_frame_seen=True, retry=False)
    if vcd:
        write_vcd(vcd, bench, peers)
    return dict(mode="checked" if checked else "filtered", phases=phases,
                clocks=clocks, status=status,
                published=[n for n, _, _ in bench.published], setup_sha256=bench.setup,
                page_swaps=bench.sim.model.swaps)


def write_vcd(path, bench, peers):
    """Actual pad events and model samples over the host-silent interval.

    The Ethernet input retains its independent, sub-clock edge times.
    Each USB peer supplies the next sample on the falling edge. Driven
    outputs and program counters update on the rising edge. The IRQ
    flags are observed once per period on its falling edge.
    """
    pins = [("clk", 1), ("usb_dm", 1), ("usb_dp", 1), ("usb_enable", 1),
            ("rx", 1), ("tx_p", 1), ("tx_n", 1), ("tx_enable", 1), ("go", 1),
            ("test_index", 3), ("irq", 8)] + [("pc%d" % i, 5) for i in range(4)]
    ids = {name: (chr(65+i), bits) for i, (name, bits) in enumerate(pins)}
    last = {}
    sim = bench.sim

    def emit(when, **values):
        lines = []
        for name, value in values.items():
            if last.get(name) != value:
                last[name] = value
                code, width = ids[name]
                lines.append(f"{value}{code}" if width == 1 else f"b{value:b} {code}")
        if lines:
            out.write(f"#{when}\n" + "\n".join(lines) + "\n")

    def outputs(k, bus):
        enabled = sim.oe[k]
        wire = sim.out[k] if enabled & PAIR else bus
        tx = sim.out[k] >> TD
        return dict(usb_dm=(wire >> DM) & 1, usb_dp=(wire >> (DM+1)) & 1,
                    usb_enable=int(bool(enabled & PAIR)), tx_p=tx & 1, tx_n=(tx >> 1) & 1,
                    tx_enable=int(bool(enabled & TX_PAIR)),
                    **{"pc%d" % i: pc for i, pc in enumerate(sim.pc[k])})

    with Path(path).open("w") as out:
        out.write("$timescale 1ps $end\n$scope module mimic $end\n")
        for name, (code, width) in ids.items():
            out.write(f"$var wire {width} {code} {name} $end\n")
        out.write("$upscope $end\n$enddefinitions $end\n")
        clock = 0
        for index, peer in enumerate(peers):
            events = iter(peer.events)
            event = next(events, None)
            offset = clock * PERIOD
            for _ in range(peer.cycles):
                k, t = bench.start + clock, clock * PERIOD
                bus = sim.inp[k]
                emit(t, clk=0, test_index=index, irq=bench.flags[clock], go=(bus >> GO) & 1,
                     **({"rx": 0} if t == 0 else {}), **outputs(k-1, bus))
                for boundary in (t + HALF, t + PERIOD):
                    while event and offset + event[0] < boundary:
                        emit(offset + event[0], rx=event[1])
                        event = next(events, None)
                    if boundary == t + HALF:
                        emit(boundary, clk=1, **outputs(k, bus))
                clock += 1
            assert not event
        assert len(bench.flags) == clock
        emit(clock*PERIOD, clk=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["overlap", "filtered", "checked"])
    parser.add_argument("--report", help="eight bytes, in hexadecimal")
    parser.add_argument("--vcd", type=Path, help="optional waveform, host-silent clocks only")
    args = parser.parse_args()
    default = {"overlap": Case().payload, "filtered": DEFAULT, "checked": REPORT}[args.mode]
    try:
        report = default if args.report is None else bytes.fromhex(args.report)
    except ValueError:
        parser.error("supply exactly eight bytes in hexadecimal")
    if len(report) != 8:
        parser.error("supply exactly eight bytes in hexadecimal")
    result = (simultaneous(report, args.vcd) if args.mode == "overlap"
              else transfer(report, args.vcd, checked=args.mode == "checked"))
    print(json.dumps(result, indent=2))
