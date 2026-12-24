# SPDX-License-Identifier: Apache-2.0
"""Construct pin expectations analytically, with no instruction or chip simulator."""
from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
from random import Random
from struct import pack
import subprocess
from zlib import decompress

from read import BLANK, HERE, inspect, stations

PERIOD = 198


def arming():
    data = json.loads((HERE / "evidence/fair.json").read_bytes())
    inspect(data, "fair")
    return decompress(b64decode(data["tape"]))[:16*data["setup"]]


def learn_lead(phase, rng):
    table = [0] + [((k*5 + phase) % 16) for k in range(1,16)]
    order = list(range(1,16))
    rng.shuffle(order)
    levels = [0] * (70 + phase)
    for key in order:
        pair = key | (table[key] << 4)
        levels.extend([0x8000 | pair]*16 + [pair]*8)
    return levels, table


def events(phase):
    rng = Random(1234+phase)
    levels, table = learn_lead(phase, rng)
    commit = len(levels)
    ask = commit + 5
    # SM0 and 1 release at 101 and 200, then alternate at 99-clock
    # intervals. The first SM1 handoff at or after the request is ours.
    grant = 200 + ((ask - 200 + PERIOD - 1) // PERIOD) * PERIOD
    left, right = grant+100, grant+199
    levels.extend([0xc002]*10 + [2]*400)
    first = len(levels)
    tests = list(range(1,16))
    rng.shuffle(tests)
    tests.extend(rng.randrange(1,16) for _ in range(128))
    levels.extend(2*k for k in tests)
    levels.extend([2]*6)
    answer = []
    for i in range(len(levels)+1):
        beat = i == 0 or (i >= 102 and (i-102) % 99 == 0 and i not in (left,right))
        code = 0 if i < left+2 else table[levels[i-3] >> 1]
        answer.append((code << 4) | (int(beat)<<2) | int(i >= left) | (int(i >= right)<<1))
    receipt, = stations(levels, answer[:-1], True, True, False)
    assert receipt["ready"] == [left, right]
    receipt.update(grant=grant, request=ask, phase=phase)
    return levels, answer, table, first, receipt


def make(setup, shift):
    inputs, answer, table, first, receipt = events(shift)
    raw = bytearray(setup)

    def clock(pins, result, flags=0, addr=0, data=0):
        raw.extend(pack("<HHBBIHB3x", 256 | pins, 0, flags, addr, data, result << 8, 0))

    for i, data in enumerate(inputs):
        clock(data, answer[i])
    frozen = answer[-1]
    clock(2, frozen, 2)
    for _ in range(410):
        clock(2, frozen)
    clock(2, frozen, 2, 27)
    clock(2, frozen)
    for slot, word in enumerate(BLANK):
        value = word | table[slot//2] if not slot % 2 else word
        clock(2, frozen, 12, 28, value)
        clock(2, frozen)
    receipt.update(clocks=len(raw)//16,sha256=sha256(raw).hexdigest())
    return raw, receipt, len(setup)//16+first


def replay(command, tape, phase, bad=None):
    test = subprocess.run([command], input=tape, capture_output=True, timeout=180)
    line = test.stdout + test.stderr
    if bad is None:
        assert not test.returncode and line == f"{len(tape)//16} clocks identical\n".encode(), (phase,line)
    else:
        assert test.returncode == 1 and line.startswith(
            f"clock {bad}: the Verilog drives ".encode()), (phase, line)


def corruptions(setup, tape, first, row):
    # A different query after launch must change the answer three ticks later.
    # The map in this sweep sends different keys to different replies.
    damaged = bytearray(tape)
    damaged[first*16] = 2 if tape[first*16] != 2 else 4
    yield damaged, first+3

    # Flip one answer bit for the duration of key 1's lesson, then leave
    # the entire query stream alone. The warm-up already exercises key 1.
    start = len(setup)//16
    index, = [
        i for i in range(start, first) if tape[16*i] & 15 == 1 and
        tape[16*i+1] == 0x81 and tape[16*(i-1)+1] != 0x81]
    damaged = bytearray(tape)
    for i in range(index, index+24):
        damaged[16*i] ^= 0x10
    yield damaged, start+row["ready"][0]+2


def summary(upload, rows):
    assert len(rows) == PERIOD
    assert {r["grant"]-r["request"] for r in rows} == set(range(PERIOD))
    for index in range(15):
        assert len({row["table"][index] for row in rows}) == 16
    return dict(phases=len(rows), upload=sha256(upload).hexdigest(), clocks=sum(r["clocks"] for r in rows),
                replies=sum(r["answers"] for r in rows), first=min(r["both_after"] for r in rows),
                last=max(r["both_after"] for r in rows),
                receipts_sha256=sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest(),
                earliest=min(rows,key=lambda r:r["both_after"]), latest=max(rows,key=lambda r:r["both_after"]))


def main():
    if not __debug__:
        raise RuntimeError("Enable assertions")
    p=ArgumentParser(description=__doc__)
    p.add_argument("sim", nargs="+", type=Path)
    p.add_argument("--out", type=Path, required=True)
    args=p.parse_args()
    upload=arming()
    rows=[]
    for phase in range(PERIOD):
        tape, record, first = make(upload, phase)
        for simulator in args.sim:
            replay(simulator, tape, phase)
            for damaged, bad in corruptions(upload, tape, first, record):
                replay(simulator, damaged, phase, bad)
        rows.append(record)
        if phase % 20 == 0:
            print("passed", phase, flush=True)
    run = summary(upload, rows)
    with args.out.open("x") as out:
        print(json.dumps(run, indent=2),file=out)
    print(run["clocks"],run["replies"],run["first"],run["last"])


if __name__ == "__main__":
    main()
