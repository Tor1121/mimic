# SPDX-License-Identifier: Apache-2.0
"""Conditional cycle budget for one CheckedUDP reception. See README.md."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from checked_udp import PARTS, pages, sub
from mimic import isa

# Clock separation, including the SET. Charge this entire cost *again*
# after charging the SET. There are no streams or host accesses.
PAGE = 100
DEPTH = 4
PREFIX = (9, 10, 11, 12, 13, 16, 17, 18, 19, 20, 21)
CHECKSUM = 0xd77c


def _poll(code):
    """Locate the six-clock poll, two-clock dispatch and one-clock PULL."""
    fragment = PARTS["get_word"].instructions
    assert len(fragment) == 9 and fragment[-1] == isa.encode_pull()
    start = code.index(isa.encode_pull()) - 8
    assert start >= 0
    assert code[start:start+9] == [w+start if w >> 13 == isa.OP_JMP else w
                                   for w in fragment]
    return start, len(code)-start-9


def _subtraction(width, total, pieces):
    # A nonzero piece costs two clocks per decrement plus at most
    # one extra on borrow. A zero visits neither decrement instruction.
    normal = len(sub(width)) - 2
    assert normal == 12
    return (normal + 1)*pieces + 2*total


def _service(code):
    before, after = zip(*(_poll(code[p]) for p in PREFIX))
    # Between words 4 and 5, subtract four IP identification nibbles.
    # Each of the intervening pages has two loops and one page request.
    assert all(len(code[p]) == 2*len(sub(4))+1 for p in (14, 15))
    ip = _subtraction(4, 4*15, 4) + 2*(1+PAGE)
    costs = [tail + PAGE + head + 3 + (ip if i == 4 else 0)
             for i, (tail, head) in enumerate(zip(after, before[1:]))]
    return before[0]+3, costs


def backlog(service, spacing):
    """Upper bound from word visibility to removal, through checksum word 10."""
    first, costs = service
    # If the consumer is already polling when a word arrives, at
    # most five more clocks to a fresh poll and three through PULL.
    lag = [max(8, first)]
    for clocks in costs:
        lag.append(max(8, lag[-1] + clocks - spacing))
    # TXLINK needs the slot one clock before i+4 becomes visible in TX.
    # The four words after word 10 fit without another PULL.
    return dict(spacing=spacing, removal_lags=lag,
                spare=DEPTH*spacing-1-max(lag))


def _udp():
    # Across the checksum and eight data bytes, each column sum is
    # at most 1275. Keep every possible pair of sums for a valid packet.
    maximum = 5*255
    pairs = [(h, (CHECKSUM-256*h) % 65535) for h in range(maximum+1)]
    total = max(h+l for h, l in pairs if l <= maximum)
    return _subtraction(8, total, 10)


def _nrzi():
    # SYNC followed by either DATA PID contains no run of six. The
    # carry into the other 80 bits is at most two ones.
    stuffed = (2+80)//6
    assert (96+stuffed+16)//16 == 7
    # WAIT, SET, three PULLs, six ticks per input bit, three per
    # inserted transition. Two end-of-word tests three times, at
    # most one exit jump, SET and 16 pad pairs, then publication.
    return 2 + 3 + 6*96 + 3*stuffed + 2*3 + 1 + 1 + 2*16 + 1


def _after_fcs(code):
    # The FIFO argument guarantees removal of word 10 by this point.
    # Charge every instruction on the remaining verifier pages once,
    # replacing the ten subtraction fragments by their loop bounds.
    _, tail = _poll(code[21])
    fixed = tail + sum(len(code[p]) for p in range(22, 32))
    fixed -= 9*len(sub()) + len(sub(last=True))
    # A partially traversed FIFO poll can finish in five clocks,
    # then three through PULL. The nine saved instructions suffice.
    # SM0 executes two 32-iteration loops of OUT and JMP. Each first
    # iteration has already been counted in the length of remember.
    sender = 1 + len(code[5]) + max(len(code[1]), len(code[6])) + 4*31 + len(code[7])
    # SM1 walks 21 through 31, then 3. SM0 takes 0, 5, 1 or 6, 7, 8.
    # Even competing requests are charged their full time in series.
    requests = (31-21) + 1 + 4
    # Allow eight ticks after each four-clock verdict poll, one full
    # watchdog interval for WAIT IRQ 3 and one to observe publication.
    return dict(swaps=requests*PAGE, verifier=fixed, checksum=_udp(),
                sender=sender, encoding=_nrzi(), handoffs=2*8 + 36 + 1)


def budget():
    code = {p: list(prog.instructions) for p, prog in pages().items()}
    # There are no delays on these paths. SM0 has three optional
    # side-set bits and one delay bit. SM1 has all five delay bits.
    for p in (0, 1, 3, 5, 6, 7, *range(9, 32)):
        mask = 0x100 if p in (0, 1, 5, 6, 7) else 0x1f00
        assert not any(w & mask for w in code[p])
    binary = b"".join(bytes([p, len(code[p])]) + b"".join(w.to_bytes(2, "little")
                      for w in code[p]) for p in range(32))
    service = _service(code)
    minimum = next(s for s in range(1, 154) if backlog(service, s)["spare"] >= 0)
    parts = _after_fcs(code)
    bound = sum(parts.values())
    return dict(program_sha256=sha256(binary).hexdigest(), first=service[0],
                between_pulls=service[1], minimum=backlog(service, minimum),
                at_153=backlog(service, 153), charges=parts, after_fcs=bound,
                ready_by=3000+bound, margin=12000-3000-bound)


def measured(path, limits):
    """Cross-check word spacing and publication on demo.py checked VCDs."""
    period = 20834
    trials = []
    names = {}
    last, since, irq = None, None, 0
    for row in Path(path).read_text().splitlines():
        if row.startswith("$var"):
            _, _, _, code, name, _ = row.split()
            names[code] = name
        elif row.startswith("#"):
            time = int(row[1:])
        elif row.startswith("b"):
            raw, tag = row.split()
            name, value = names[tag], int(raw[1:], 2)
            if name == "test_index":
                assert value == len(trials)
                base = time//period
                trials.append(dict(visible=[], fcs=None, publications=[]))
            if name == "pc0":
                if time == 0:               # initial state before the first edge
                    assert last is None
                    last, since = value, time
                    continue
                assert time % period == period//2
                if trials[-1]["fcs"] is None:
                    if last in (7, 13, 18) and value == last+1:
                        assert time-since == period, "stalled PUSH"
                        # PUSH writes RX0, then one TXLINK clock into TX1.
                        trials[-1]["visible"].append(time//period + 2 - base)
                    if last == 22 and value == 24:
                        trials[-1]["fcs"] = time//period + 1 - base
                last, since = value, time
            if name == "irq":
                if value & 64 and not irq & 64:
                    trials[-1]["publications"].append(time//period - base)
                irq = value
    assert [len(t["publications"]) for t in trials] == [2, 0, 1]
    for trial in trials:
        times = trial["visible"]
        assert len(times) == 15 and trial["fcs"] <= 3000
        trial["spacing"] = min(b-a for a, b in zip(times, times[1:]))
        assert trial["spacing"] >= limits["minimum"]["spacing"]
        if trial["publications"]:
            first = trial["publications"][0]
            assert 0 < first-trial["fcs"] <= limits["after_fcs"]
            trial["first_margin"] = 12000-first
    return trials


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vcd", help="optional waveform from demo.py checked")
    args = parser.parse_args()
    result = budget()
    if args.vcd:
        result["trials"] = measured(args.vcd, result)
    print(json.dumps(result, indent=2))
