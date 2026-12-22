# SPDX-License-Identifier: Apache-2.0
"""Several independently chosen turns with a single setup and no live SPI."""
import argparse
from gzip import compress
from hashlib import sha256
import json
from pathlib import Path

from mimic import regs
from mimic.store import StoreBus, StoreHost

from peers import FAULTS, Options, Peers
from repeatable import setup
from turn import REQUEST, ANSWER, Tape, bundle, read_words, replay


DEFAULT = [(REQUEST, ANSWER), (bytes(8), bytes(range(8))), (b"\xff"*8, b"\x55\xaa"*4)]


def _interval(model, peer, duration):
    writes, reads, swaps = [], [], []
    for tick in range(duration):
        mid, pads = peer.step(model.pads_out, model.pads_oe)
        addr, word = model.rx.addr, model.rx.word
        model.step(pads, mid=mid)
        if "macro: write at an address" in model.did:
            writes.append((tick, addr))
        if "macro: look" in model.did:
            reads.append((tick, word & 1023))
        if "swap done" in model.did:
            swaps.append(tick)
    return writes, reads, swaps


def run_series(pairs=DEFAULT, *, period=48000, fault="", fair=False, return_traces=False,
               configure=setup, observe=False):
    model = Tape()
    bus = StoreBus(model, lambda: 8)
    host = StoreHost(bus, model.n_sm)
    if fair:
        host.page_fair(True)
        assert bus.read(regs.PAGE_ORDER) == 1
    configure(host)
    setup_hash = sha256(model.raw).hexdigest()
    first = len(model.raw)//16
    if pairs is None:
        print("Armed. Type 2 or more request and reply pairs separated by commas.", flush=True)
        pairs = [read_words(pair) for pair in input().split(",")]
    if len(pairs) < 2 or period < 12000:
        raise ValueError("need at least two exchanges and 12000 clocks per slot")
    items = []
    for n, (request, reply) in enumerate(pairs):
        cfg = Options(fault=fault if n+1 == len(pairs) else "", phase=n*7 % 24,
                      ppm=-100 if n % 2 else 100, gap_net=510+17*n)
        peer = Peers(request, reply, cfg, series=True, toggle=n % 2)
        writes, reads, swaps = _interval(model, peer, period)
        if observe:
            print(n, hex(model.irq), len(writes), len(reads), len(swaps),
                  [s.pc for s in model.sm], flush=True)
        item = peer.finish(model.irq)
        item.update(name="turn_%d" % (n+1), origin=n*period,
                    waveform_writes=len(writes), lookups=len(reads), swaps=len(swaps))
        if item["tx"]:
            assert [i for _, i in writes] == list(reversed(range(64)))
            assert [i for _, i in reads[:256]] == list(reversed(range(256)))
            assert writes[-1][0] < reads[0][0] < item["tx"]["start"]
            assert reads[255][0] < item["tx"]["stop"]
            item.update(last_write=writes[-1][0], first_read=reads[0][0])
        if item["completed"]:
            assert [i for _, i in reads[256:]] == list(reversed(range(256, 278)))
            assert reads[256][0] >= item["tx"]["stop"]
            assert model.irq == (2 if n%2 == 0 else 0)
            item.update(next_ready=swaps[-1])
        if return_traces:
            item["rows"] = list(peer.changes())
        items.append(item)
    if fault:
        # The pulse after a failure must not start another exchange.
        for tick in range(period):
            assert model.pads_oe == 0
            value = 8 | int(tick < 4)
            model.step(value, mid=value)
    elapsed = (len(items) + int(bool(fault)))*period
    assert len(model.raw)//16 == first+elapsed
    assert set(model.raw[16*first+4::16]) == {1}
    irq = bus.read(regs.IRQ)
    levels, pending = bus.read(regs.FLEVEL), bus.read(regs.PAGE_LOAD)
    assert irq == items[-1]["irq"]
    if not fault:
        assert levels == 3 << 16 and pending == 0
    starts = [x["origin"]+x["usb"][0]["k"] for x in items]
    assert all(b-a == period for a, b in zip(starts, starts[1:]))
    result = bundle(items)
    result.update(setup=first, setup_sha256=setup_hash, period=period, fair=fair,
                  clocks=elapsed, replay_clocks=len(model.raw)//16, irq=irq,
                  flevel=levels, pending=pending, replay_sha256=sha256(model.raw).hexdigest())
    return result, model.raw


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("words", nargs="*", help="space-separated request reply pairs or -")
    ap.add_argument("--stress", action="store_true", help="compress each slot to 12288 clocks")
    ending = ap.add_mutually_exclusive_group()
    ending.add_argument("--loss", action="store_true", help="omit last ACK and give one extra pulse")
    ending.add_argument("--fault", choices=FAULTS, default="", help="damage last and pulse again")
    ap.add_argument("--fair", action="store_true")
    ap.add_argument("--sim", type=Path, action="append", default=[])
    ap.add_argument("--wires", type=Path)
    ap.add_argument("--tape", type=Path)
    ap.add_argument("--observe", action="store_true")
    args = ap.parse_args()
    if args.words == ["-"]:
        pairs = None
    elif args.words:
        pairs = [read_words(" ".join(args.words[n:n+2])) for n in range(0, len(args.words), 2)]
    else:
        pairs = DEFAULT
    result, tape = run_series(pairs, period=12288 if args.stress else 48000,
                              fault="no_ack" if args.loss else args.fault, fair=args.fair,
                              return_traces=bool(args.wires), observe=args.observe)
    for sim in args.sim:
        replay(sim, tape)
    result["rtl_matches"] = len(args.sim)
    if args.tape:
        with args.tape.open("xb") as out:
            out.write(compress(tape, mtime=0))
    if args.wires:
        with args.wires.open("x", encoding="ascii") as out:
            json.dump(result, out, separators=(",", ":"))
            out.write("\n")
        for case in result["cases"]:
            del case["rows"]
    print(json.dumps(result))


if __name__ == "__main__":
    main()
