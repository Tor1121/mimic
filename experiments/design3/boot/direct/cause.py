# SPDX-License-Identifier: Apache-2.0
"""Predict the response to a late write, then read the compiled SM3 and store signals."""
from argparse import ArgumentParser
from collections import Counter, namedtuple
from gzip import decompress
from hashlib import sha256
import json
from pathlib import Path


FIELDS = "edge now pc stall delay x irq5 write engine have lookup answer mem_write ahead address"
Signal = namedtuple("Signal", FIELDS)
OBSERVATION = "64c815950e662cc7426d5162b2c0c162b4c1b8483a41331d90049e2c29179799"
READ = 41900
FIRST = 41865
LAST = 41929


def require(ok, message):
    if not ok:
        raise ValueError(message)


def writes(edge):
    return {edge-30: 27, **{edge-26+4*k: 28 for k in range(7)}, edge: 5}


def forecast(edge):
    """No trace input. FIFO and answer use the bus. Read-ahead uses memory only."""
    commands = writes(edge)
    # STORE_PTR and STORE_DATA terminate inside the store. A FIFO strobe
    # can overlap either. IRQ_FORCE goes on to the shared register bus.
    bus = {i for i, reg in commands.items() if reg == 5}
    occupied = {i+d for i, reg in commands.items() if reg == 28 for d in (0, 1)}
    occupied.add(edge-29)  # read-ahead after STORE_PTR

    def available(first, busy):
        while first in busy:
            first += 1
        return first
    rx = available(READ+7, bus)
    fetch = available(rx+1, occupied)
    tx = available(fetch+1, bus)
    return rx, fetch, tx, tx-(READ+9)


def verify(raw):
    lines = raw.decode().splitlines()
    require(lines[0] == FIELDS and len(lines) == 7476, "Wrong trace shape")
    it = iter(lines[1:])
    lag, paths = [], Counter()
    for edge in range(FIRST, LAST+1):
        rows = {}
        for n in range(41835, 41950):
            v = Signal(*map(int, next(it).split()))
            require(v.edge == edge and n == v.now, "Missing clock")
            rows[n] = v
        write = {n: r.write for n, r in rows.items() if r.write != -1}
        require(write == writes(edge), "Different publication sequence")
        read, jump, dest = (rows[READ+k] for k in (0, 1, 2))
        ready = edge < READ
        require((read.pc, read.stall, read.delay, read.irq5) == (7, 0, 0, int(ready)) and
                (jump.pc, jump.x) == (8, 0xffffffff if ready else 0) and
                dest.pc == (9 if ready else 24), "Wrong decision edge")
        def times(test):
            return [n for n, row in rows.items() if test(row)]
        if ready:
            require([r.address for r in rows.values() if r.lookup] == list(range(1017, 1024)),
                    "Report lookup order")
            continue
        rx, fetch, tx, wait = forecast(edge)
        require(times(lambda r: r.engine == 4) == [rx] and
                times(lambda r: r.lookup) == [fetch] and rows[fetch].address == 0 and
                times(lambda r: r.engine == 5) == [tx], "Wrong FIFO or SRAM service")
        require(times(lambda r: r.have) == list(range(rx+1, fetch+1)) and
                times(lambda r: r.answer) == list(range(fetch+1, tx+1)), "Wrong lookup state")
        require(all(rows[n].mem_write or rows[n].ahead for n in range(rx+1, fetch))
                and not rows[fetch].mem_write and not rows[fetch].ahead, "Wrong memory conflict")
        require(times(lambda r: r.stall) == list(range(READ+11, READ+11+wait)) and
                all(rows[n].pc == 27 for n in range(READ+11, READ+12+wait)), "Changed OUT stall")
        lag.append(10+wait)
        paths[f"{rx-READ}/{fetch-READ}/{tx-READ}"] += 1
    return lag, dict(sorted(paths.items()))


def review(raw, windows):
    observed, paths = verify(raw)
    require(sha256(raw).hexdigest() == OBSERVATION, "Modified observation")
    require(windows["cases"] == 130 and set(windows["windows"]) == {"valid", "ones"},
            "Missing wire measurements")
    for result in windows["windows"].values():
        require(result["first_nak"] == windows["start"]+READ and
                result["last_data"]+1 == result["first_nak"] and
                result["turnaround"] == observed, "Wire and controller disagree")
    return dict(cases=LAST-FIRST+1, earliest_nak=READ, paths=paths, observed=observed,
                trace=OBSERVATION)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("trace", type=Path)
    p.add_argument("windows", type=Path)
    args = p.parse_args()
    data = args.trace.read_bytes()
    if args.trace.suffix == ".gz":
        data = decompress(data)
    print(json.dumps(review(data, json.loads(args.windows.read_bytes())), indent=2))
