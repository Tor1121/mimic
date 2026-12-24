# SPDX-License-Identifier: Apache-2.0
"""Several independently chosen turns with a single setup and no live SPI."""
import argparse
from gzip import compress
from hashlib import sha256
import json
from pathlib import Path

from mimic import regs
from mimic.store import StoreBus, StoreHost

from peers import FAULTS, Options, Peers, reply_frame
from repeatable import setup
from turn import REQUEST, ANSWER, Tape, bundle, read_words, replay


DEFAULT = [(REQUEST, ANSWER), (bytes(8), bytes(range(8))), (b"\xff"*8, b"\x55\xaa"*4)]


def _interval(model, peer, duration, *, until_next=False, track=False):
    writes, reads, swaps = [], [], []
    queued = 0
    for tick in range(duration):
        # Start a fresh decoder at the next USB enable. Neither the
        # receiver nor the application uses any internal machine state.
        if until_next and peer.count == 4 and model.pads_oe & 12:
            break
        mid, pads = peer.step(model.pads_out, model.pads_oe)
        addr, word = model.rx.addr, model.rx.word
        model.step(pads, mid=mid)
        if track and peer.rx and tick >= peer.rx["start"]:
            queued = max(queued, len(model.fifo[0].rx) + len(model.fifo[1].tx))
        if "macro: write at an address" in model.did:
            writes.append((tick, addr))
        if "macro: look" in model.did:
            reads.append((tick, word & 1023))
        if "swap done" in model.did:
            swaps.append(tick)
    if until_next:
        assert peer.age < duration, 'next poll missing'
    return writes, reads, swaps, queued


def run_series(pairs=DEFAULT, *, period=48000, fault="", fair=False, return_traces=False,
               configure=setup, observe=False, timer=False, identifiers=None, service=None):
    model = Tape()
    bus = StoreBus(model, lambda: 8)
    host = StoreHost(bus, model.n_sm)
    if fair:
        host.page_fair(True)
        assert bus.read(regs.PAGE_ORDER) == 1
    if timer and period != 48000:
        raise ValueError("use the 48000-clock minimum with timer")
    if identifiers is not None and service is not None:
        raise ValueError("the external socket already supplies its own IDs")
    changing = identifiers is not None or service is not None
    if changing:
        configure(host, timer=timer, variable_ip=True)
    elif timer:
        configure(host, timer=True)
    else:
        configure(host)
    setup_hash = sha256(model.raw).hexdigest()
    first = len(model.raw)//16
    if pairs is None:
        print("Armed. Type 2 or more request and reply pairs separated by commas.", flush=True)
        pairs = [read_words(pair) for pair in input().split(",")]
    if len(pairs) < 2 or period < 12000:
        raise ValueError("need at least two exchanges and 12000 clocks per slot")
    if identifiers is not None:
        if len(identifiers) != len(pairs) or any(not 0 <= value <= 65535 for value in identifiers):
            raise ValueError("supply one 16-bit IP identification per exchange")
    items, elapsed = [], 0
    for n, (request, reply) in enumerate(pairs):
        cfg = Options(fault=fault if n+1 == len(pairs) else "", phase=n*7 % 24,
                      ppm=-100 if n % 2 else 100, gap_net=510+17*(n % 24))
        respond = service
        if identifiers is not None and cfg.fault != "reflect":
            def respond(_, data=reply, error=cfg.fault, ident=identifiers[n]):
                return reply_frame(data, error, ident=ident)
        peer = Peers(request, reply, cfg, series=True, toggle=n % 2, launch=not timer or n == 0,
                     service=respond)
        advance = timer and n+1 < len(pairs)
        writes, reads, swaps, queued = _interval(model, peer, 2*period if advance else period,
                                                until_next=advance, track=changing)
        if observe:
            print(n, hex(model.irq), len(writes), len(reads), len(swaps),
                  [s.pc for s in model.sm], flush=True)
        item = peer.finish(model.irq)
        item.update(name="turn_%d" % (n+1), origin=elapsed,
                    waveform_writes=len(writes), lookups=len(reads), swaps=len(swaps))
        if changing and peer.wire:
            item["ip_id"] = int.from_bytes(peer.wire[18:20], "big")
            item["rx_fifo_peak"] = queued
        if item["tx"]:
            assert [i for _, i in writes] == list(reversed(range(64)))
            assert [i for _, i in reads[:256]] == list(reversed(range(256)))
            assert writes[-1][0] < reads[0][0] < item["tx"]["start"]
            assert reads[255][0] < item["tx"]["stop"]
            item.update(last_write=writes[-1][0], first_read=reads[0][0])
        if item["completed"]:
            end = 274 if changing else 278
            assert [i for _, i in reads[256:]] == list(reversed(range(256, end)))
            assert reads[256][0] >= item["tx"]["stop"]
            assert model.irq == (2 if n%2 == 0 else 0)
            item["last_swap" if timer else "next_ready"] = swaps[-1]
        if return_traces:
            item["rows"] = list(peer.changes())
        items.append(item)
        elapsed += peer.age
    if fault:
        # The pulse after a failure must not start another exchange.
        for tick in range(period):
            assert model.pads_oe == 0
            value = 8 | int(tick < 4)
            model.step(value, mid=value)
        elapsed += period
    assert len(model.raw)//16 == first+elapsed
    assert set(model.raw[16*first+4::16]) == {1}
    irq = bus.read(regs.IRQ)
    levels, pending = bus.read(regs.FLEVEL), bus.read(regs.PAGE_LOAD)
    assert irq == items[-1]["irq"]
    if not fault:
        assert levels == 3 << 16 and pending == 0
    starts = [x["origin"]+x["usb"][0]["k"] for x in items]
    intervals = [b-a for a, b in zip(starts, starts[1:])]
    if timer:
        assert all(n >= period for n in intervals)
        active = [t for t, pad in enumerate(model.raw[16*first:-3*16:16]) if pad & 1]
        assert active == list(range(4)) + (list(range(elapsed-period, elapsed-period+4))
                                           if fault else [])
    else:
        assert all(n == period for n in intervals)
    result = bundle(items)
    result.update(setup=first, setup_sha256=setup_hash, period=period, fair=fair,
                  clocks=elapsed, replay_clocks=len(model.raw)//16, irq=irq,
                  flevel=levels, pending=pending, replay_sha256=sha256(model.raw).hexdigest())
    if timer:
        result.update(period=None, holdoff=period, intervals=intervals)
    if changing:
        result["variable_ip"] = True
    return result, model.raw


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("words", nargs="*", help="space-separated request reply pairs or -")
    timing = ap.add_mutually_exclusive_group()
    timing.add_argument("--timer", action="store_true", help="one launch and a 48000-clock holdoff")
    timing.add_argument("--stress", action="store_true", help="compress each slot to 12288 clocks")
    ending = ap.add_mutually_exclusive_group()
    ending.add_argument("--loss", action="store_true", help="omit last ACK and give one extra pulse")
    ending.add_argument("--fault", choices=FAULTS, default="", help="damage last and pulse again")
    ap.add_argument("--identifiers", help="comma-separated hexadecimal IPv4 IDs, one per exchange")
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
    identifiers = None if args.identifiers is None else [int(v, 16) for v in args.identifiers.split(",")]
    result, tape = run_series(pairs, period=12288 if args.stress else 48000, identifiers=identifiers,
                              fault="no_ack" if args.loss else args.fault, fair=args.fair,
                              return_traces=bool(args.wires), observe=args.observe, timer=args.timer)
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
