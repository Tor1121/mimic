# SPDX-License-Identifier: Apache-2.0
"""One simulated chip, a private Linux kernel and one USB IN/OUT pair.

Run in a fresh user and network namespace. The existing TAP fixture
requires that the only pre-existing interface be loopback.
"""
import argparse
from functools import partial
import gzip
import json
import os
from pathlib import Path
import select
import socket

from eth_10base_t import frame
from linux_reply import REMOTE, counters, link, transform

from peers import Options, TX_MARKER, network
from single import arm
from turn import REQUEST, bundle, replay, run


def _application(message, marker=TX_MARKER):
    """Parse the socket data, change the bytes and construct a reply payload."""
    head = b"\x01\x08" + marker
    if len(message) != len(head)+16 or not message.startswith(head):
        raise ValueError("unexpected request payload")
    packet = message[-16:]
    assert all(packet[n] ^ packet[n+4] == 255 for n in (*range(4), *range(8, 12)))
    source = packet[:4]+packet[8:12]
    result = transform(source)
    reply = b"\x01\x08"
    for word in (result[:4], result[4:]):
        reply += word + bytes(x ^ 255 for x in word)
    return source, result, reply


def _datagram(tap, sock, request, marker=TX_MARKER):
    # A corrupted request must reach the isolated kernel's UDP error
    # counter without reaching this socket. The good request follows.
    before = counters()
    damaged = bytearray(request)
    damaged[-1] ^= 1
    if os.write(tap, damaged) != len(damaged):
        raise RuntimeError("incomplete test write")
    sock.settimeout(0.25)
    try:
        sock.recvfrom(2048)
    except socket.timeout:
        pass
    else:
        raise AssertionError("bad UDP checksum accepted")
    assert counters()["InCsumErrors"] == before["InCsumErrors"] + 1
    sock.settimeout(5)
    if os.write(tap, request) != len(request):
        raise RuntimeError("incomplete request write")
    payload, address = sock.recvfrom(2048)
    if address != REMOTE:
        raise ValueError("unexpected source")
    source, result, reply = _application(payload, marker)
    if sock.sendto(reply, REMOTE) != len(reply):
        raise RuntimeError("incomplete UDP response")
    while select.select([tap], [], [], 5)[0]:
        outgoing = os.read(tap, 2048)
        if outgoing[12:14] != b"\x08\x00":
            continue
        assert outgoing[42:] == reply
        assert network(frame(outgoing), returning=True) == result
        after = counters()
        delta = {key: after[key]-before[key]
                 for key in ("InDatagrams", "OutDatagrams", "InCsumErrors")}
        assert set(delta.values()) == {1}
        return source, result, outgoing, delta
    raise TimeoutError("no IPv4 reply from the private kernel")


def kernel(request, *, damaged=False):
    if {name for _, name in socket.if_nameindex()} != {"lo"}:
        raise RuntimeError("use a fresh unshare --net namespace with only loopback")
    if len(request) != 8:
        raise ValueError("an eight-byte USB report is required")
    delivery = {}

    def answer(observed):
        with link() as (tap, sock):
            source, sent, body, delta = _datagram(tap, sock, observed)
        delivery.update(socket=source.hex(), answer=sent.hex(), response=body.hex(),
                        counters=delta, ip_id=int.from_bytes(body[18:20], "big"))
        if damaged:
            body = body[:24] + bytes([body[24] ^ 1]) + body[25:]
        return frame(body)

    config = Options(fault="ip" if damaged else "")
    item, peers, tape = run(request, transform(request), config,
                            setup=partial(arm, variable_ip=True), service=answer)
    assert item["request"] == delivery["socket"] and item["reply"] == delivery["answer"]
    assert item["completed"] != damaged
    if not damaged:
        assert item["rx"]["bytes"][:-8] == delivery["response"]
    item["kernel"] = delivery
    return item, peers, tape


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", nargs="?", default=REQUEST.hex())
    parser.add_argument("--damage", action="store_true")
    parser.add_argument("--sim", type=Path, action="append", default=[])
    parser.add_argument("--output", type=Path, help="new directory for tapes and wires")
    parser.add_argument("--suite", action="store_true", help="two exchanges plus corrupted IP")
    args = parser.parse_args()
    first = bytes.fromhex(args.report)
    if args.suite and args.damage:
        parser.error("--suite includes its own damage control")
    tests = [("damaged_kernel" if args.damage else "kernel", first, args.damage)]
    if args.suite:
        tests.extend((("other_kernel", bytes(x ^ 255 for x in first), False),
                      ("damaged_kernel", first, True)))
    if args.output:
        args.output.mkdir()
    for name, data, damaged in tests:
        item, peers, tape = kernel(data, damaged=damaged)
        for sim in args.sim:
            replay(sim, tape)
        item["rtl_matches"] = len(args.sim)
        item["name"] = name
        print(json.dumps(item), flush=True)
        if args.output:
            with (args.output / (item["replay_sha256"]+".gz")).open("xb") as out:
                out.write(gzip.compress(tape, mtime=0))
            item["rows"] = list(peers.changes())
            with (args.output / (name+".json")).open("x", encoding="ascii") as out:
                json.dump(bundle([item]), out, separators=(",", ":"))
                out.write("\n")


if __name__ == "__main__":
    main()
