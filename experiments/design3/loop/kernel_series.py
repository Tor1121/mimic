# SPDX-License-Identifier: Apache-2.0
"""A sequence of reports and replies on one simulated chip and one local UDP socket."""
import argparse
from gzip import compress
import json
from pathlib import Path

from eth_10base_t import frame
from linux_reply import link, transform

from kernel_turn import _datagram
from peers import SERIES_MARKER
from series import DEFAULT, run_series
from turn import replay


def exchanges(reports, *, timer=True, damage=False, rows=False):
    if len(reports) < 2 or any(len(data) != 8 for data in reports):
        raise ValueError("supply at least two eight-byte reports")
    pairs = [(data, transform(data)) for data in reports]
    log = []

    def respond(wire):
        # The socket receives the chip's actual frame, without its FCS.
        # No expected request or answer is supplied to the application.
        source, sent, body, delta = _datagram(tap, sock, wire, SERIES_MARKER)
        log.append(dict(socket=source.hex(), answer=sent.hex(), response=body.hex(),
                        counters=delta, ip_id=int.from_bytes(body[18:20], "big")))
        if damage and len(log) == len(reports):
            body = body[:24] + bytes([body[24] ^ 1]) + body[25:]
        return frame(body)

    # link() first requires a new network namespace containing only
    # loopback. All turns use the same socket and temporary TAP.
    with link() as (tap, sock):
        result, tape = run_series(pairs, timer=timer, fault="ip" if damage else "",
                                  return_traces=rows, service=respond)
    assert len(log) == len(result["cases"]) == len(reports)
    for item, entry in zip(result["cases"], log):
        assert entry["socket"] == item["request"] and entry["answer"] == item["reply"]
        assert entry["ip_id"] == item["ip_id"]
        if item["fault"]:
            assert not item["completed"] and len(item["usb"]) == 3
        else:
            assert item["completed"] and item["rx"]["bytes"][:-8] == entry["response"]
        item["kernel"] = entry
    return result, tape


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", nargs="*", help="hexadecimal USB input reports")
    parser.add_argument("--pulses", action="store_true", help="external trigger every 48000 clocks")
    parser.add_argument("--rows", action="store_true", help="include explicit samples in JSON")
    end = parser.add_mutually_exclusive_group()
    end.add_argument("--damage", action="store_true", help="corrupt the last reply's IPv4 checksum")
    end.add_argument("--suite", action="store_true", help="clean and damaged runs")
    parser.add_argument("--output", type=Path, help="new directory for record and manifest")
    parser.add_argument("--sim", type=Path, action="append", default=[])
    args = parser.parse_args()
    reports = [bytes.fromhex(x) for x in args.reports] or [r for r, _ in DEFAULT]
    if args.output:
        args.output.mkdir()
    setups = set()
    for damage in ((False, True) if args.suite else (args.damage,)):
        item, tape = exchanges(reports, timer=not args.pulses, damage=damage, rows=args.rows)
        setups.add(item["setup_sha256"])
        assert len(setups) == 1
        for sim in args.sim:
            replay(sim, tape)
        item["rtl_matches"] = len(args.sim)
        if args.output:
            name = "damaged" if damage else "clean"
            with (args.output/(item["replay_sha256"]+".gz")).open("xb") as f:
                f.write(compress(tape, mtime=0))
            with (args.output/(name+".json")).open("x", encoding="ascii") as f:
                json.dump(item, f, separators=(",", ":") if args.rows else None,
                          indent=None if args.rows else 2)
                f.write("\n")
        for case in item["cases"]:
            print(case["request"], "->", case["reply"], "ID %04x" % case["ip_id"],
                  "accepted" if case["completed"] else "rejected", flush=True)
        print(json.dumps({k: v for k, v in item.items() if k != "cases"}), flush=True)


if __name__ == "__main__":
    main()
