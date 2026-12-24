# SPDX-License-Identifier: Apache-2.0
"""Run one same-chip turn or export paired-pin traces for review."""
import argparse
from gzip import compress
from hashlib import sha256
import json
from pathlib import Path
from struct import pack
import subprocess

from mimic import regs
from mimic.store import MimicStore, StoreBus, StoreHost

from single import arm
from peers import CLOCK, COLUMNS, FAULTS, Options, Peers

REQUEST = bytes.fromhex("7fc3ff018000a601")
ANSWER = bytes.fromhex("abffffffffffffcd")
DURATION = 10240


class Tape(MimicStore):
    """Record only bus transactions, pin samples and observable answers."""
    def __init__(self):
        super().__init__()
        self.raw = bytearray()

    def step(self, pads_in=0, bus=None, mid=None):
        answer = super().step(pads_in, bus, mid)
        flags, address, data = int(mid is not None), 0, 0
        if bus:
            address = bus[1]
            if bus[0] == "w":
                flags |= 2
                data = bus[2]
            else:
                flags |= 4
                if answer is not None:
                    flags |= 8
                    data = answer
        self.raw.extend(pack("<HHBBIHBxxx", pads_in, mid or 0, flags, address, data & 0xFFFFFFFF,
                             self.pads_out, self.pads_oe))
        return answer


def replay(simulator, trace):
    actual = subprocess.run([str(simulator)], input=trace, capture_output=True)
    assert actual.returncode == 0, (actual.stdout, actual.stderr)
    assert actual.stdout == f"{len(trace)//16} clocks identical\n".encode()


def read_words(text):
    words = [bytes.fromhex(w) for w in text.strip().split()]
    if len(words) != 2 or any(len(w) != 8 for w in words):
        raise ValueError("supply two words of 16 hex digits each, separated by space")
    return words


def run(request=REQUEST, reply=ANSWER, cfg=Options(), *, setup=arm, duration=DURATION,
        service=None, inspect=False, late_in=False, late_ack=False):
    model = Tape()
    bus = StoreBus(model, lambda: 8)
    setup(StoreHost(bus, model.n_sm))
    stamp = sha256(model.raw).hexdigest()
    first = len(model.raw)//16
    if request is None:
        print("Armed. Type the report and the independent reply.", flush=True)
        request, reply = read_words(input())
    peers = Peers(request, reply, cfg, service=service)
    for _ in range(duration):
        mid, pads = peers.step(model.pads_out, model.pads_oe)
        model.step(pads, mid=mid)
    assert len(model.raw)//16 == first+duration
    assert set(model.raw[16*first+4::16]) == {1}  # both edges, no host accesses
    irq = bus.read(regs.IRQ)
    levels, pending = bus.read(regs.FLEVEL), bus.read(regs.PAGE_LOAD)
    if inspect:
        print("end", hex(irq), hex(levels), hex(pending), [sm.pc for sm in model.sm], flush=True)
    item = peers.finish(irq, late_in=late_in, late_ack=late_ack)
    if item["completed"]:
        assert not levels and not pending
    item.update(setup=first, setup_sha256=stamp, replay_sha256=sha256(model.raw).hexdigest(),
                replay_clocks=len(model.raw)//16, flevel=levels, pending=pending)
    return item, peers, model.raw


def bundle(cases):
    return dict(format=1, clock_hz=CLOCK, columns=COLUMNS, cases=cases)


def examples():
    return [
        ("clean", REQUEST, ANSWER, ""),
        ("new_report", bytes(8), ANSWER, ""),
        ("new_reply", REQUEST, bytes(range(8)), ""),
        ("bad_crc", REQUEST, ANSWER, "usb_crc"),
        ("bad_udp", REQUEST, ANSWER, "udp"),
        ("lost_ack", REQUEST, ANSWER, "no_ack"),
    ]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("words", nargs="*", help="request reply, or - to prompt after loading")
    ap.add_argument("--fault", choices=FAULTS, default="")
    ap.add_argument("--examples", action="store_true")
    ap.add_argument("--wires", type=Path)
    ap.add_argument("--tapes", type=Path)
    ap.add_argument("--sim", action="append", default=[], type=Path)
    ap.add_argument("--inspect", action="store_true")
    args = ap.parse_args()
    if args.examples:
        if args.words or args.fault:
            ap.error("the example list defines its own inputs")
        cases = examples()
    else:
        req, ans = ((None, None) if args.words == ["-"] else
                    read_words(" ".join(args.words)) if args.words else (REQUEST, ANSWER))
        cases = [("turn", req, ans, args.fault)]
    if args.tapes:
        args.tapes.mkdir(parents=True, exist_ok=True)
    saved = []
    for name, request, reply, fault in cases:
        item, peers, tape = run(request, reply, Options(fault=fault), inspect=args.inspect)
        item["name"] = name
        for simulator in args.sim:
            replay(simulator, tape)
        item["rtl_matches"] = len(args.sim)
        if args.tapes:
            (args.tapes / (item["replay_sha256"]+".gz")).write_bytes(compress(tape, mtime=0))
        print(json.dumps(item), flush=True)
        if args.wires:
            item["rows"] = list(peers.changes())
            saved.append(item)
    if saved:
        assert len({x["setup_sha256"] for x in saved}) == 1
        with args.wires.open("x", encoding="ascii") as out:
            json.dump(bundle(saved), out, separators=(",", ":"))
            out.write("\n")


if __name__ == "__main__":
    main()
