# SPDX-License-Identifier: Apache-2.0
"""Predict every host read and every output pin without a receiver model."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from random import Random
from struct import Struct
import subprocess

from mimic import regs as R
from mimic.store import StoreHost
from capture import DEPTH, HOLDOFF, arm, retrieve, unpack

STEP = Struct("<HHBBIHB3x")


def check(value, message):
    if not value:
        raise ValueError(message)


class Bus:
    def __init__(self):
        self.steps = bytearray()
        self.reads = []
        self.align = 0

    def write(self, addr, value):
        self.steps += STEP.pack(0, 0, 2, addr, value, 0, 0)
        if R.is_sequenced(addr):
            self.idle(2)
        if addr in (R.STORE_PTR, R.STORE_DATA):
            self.idle(1)

    def read(self, addr):
        a, value = self.reads.pop()
        check(a == addr, "unexpected read")
        self.steps += STEP.pack(0, 0, 12, addr, value, 0, 0)
        if addr == R.STORE_DATA:
            self.idle(1)
        return value

    def idle(self, count=1):
        self.steps += bytes(count*16)

    def capture(self, wires, base, edge, next_word):
        # The synchronizers see 0 at setup. Drive non-probe inputs
        # high throughout the challenge to catch a wrong pin selection.
        other = 0xffff ^ (7 << base)
        self.align = len(self.steps)//16
        for w in wires:
            self.steps += STEP.pack((w << base) | other, 0, 0, 0, 0, 0, 0)
        history = wires[edge-DEPTH:edge]
        stored = [None] * 1024
        for i in range(512):
            bits = 0
            for level in history[10*i:10*i+10]:
                bits = (bits << 3) | level
            idx = (next_word + 2*i) % 1024
            stored[idx:idx+2] = [bits & 65535, bits >> 15]
        self.reads = [(R.IRQ, 7), (R.FDEBUG, 2 << R.FDEBUG_TXSTALL_LSB),
                      (R.sm_reg(1, R.SM_DBG_Y), 1023-next_word)]
        self.reads.extend((R.STORE_DATA, value) for value in stored)
        self.reads.reverse()


def end(visible):
    # First pair whose closing JMP PIN can sample raised IRQ0.
    k = max(1, (visible-10+9)//10)
    while 10*k+9+int(k%512 == 0) < visible:
        k += 1
    return 10*k-2, 2*k % 1024


def make_tape(wires, trigger, base, visible):
    host = StoreHost(Bus())
    arm(host, trigger, base)
    edge, next_word = end(visible)
    check(HOLDOFF < edge <= len(wires)-20, "window")
    check(len(host.bus.steps) % 16 == 0, "alignment")
    host.bus.capture(wires, base, edge, next_word)
    cursor, words = retrieve(host)
    check(not host.bus.reads, "unread register")
    check(bytes(unpack(cursor, words)) == wires[edge-DEPTH:edge], "round trip")
    return host.bus.steps, edge, cursor


def run(sim, tape, expect_fault=None):
    res = subprocess.run([str(sim)], input=tape, capture_output=True)
    if expect_fault is None:
        if res.returncode or res.stdout != f"{len(tape)//16} clocks identical\n".encode() or res.stderr:
            raise RuntimeError(str(sim) + " " + (res.stdout+res.stderr).decode()[:512])
    else:
        check(res.returncode == 1 and expect_fault in res.stdout, "missing rejection")


def patterns():
    # One edge per run. Before holdoff every wire is independent.
    # Sweep a whole block either side of a wrap. Include both the
    # extra JMP slot and the following nine-clock service.
    for i in range(30):
        t = 2*DEPTH - 17 + i
        yield f"wrap-{i:02}", t, i%14
    for i in (1, 2, 3, 4, 7, 16, 64):
        yield f"lap-{i:02}", i*DEPTH + 129 + i, (i*5) % 14


def trial(name, t, base):
    rng = Random(t)
    wires = bytearray(rng.randrange(8) for _ in range(t+256))
    for j in range(HOLDOFF-8, t):
        wires[j] &= 3
    wires[t] |= 4
    tape, edge, cursor = make_tape(wires, "rising", base, t+16)
    check(t < edge, "lost trigger")
    return tape, dict(name=name, base=base, trigger=t, after=edge-t-1, cursor=cursor,
                      sha256=sha256(tape).hexdigest(), clocks=len(tape)//16)


def faults(sim, tape):
    # Corrupt a read expectation and change an actual pad clock that
    # would have been in the frozen window. Both must fail on a data read.
    for offset in (-32+6, -16*(1024*2+512)-16*1):
        edited = tape[:]
        edited[offset] ^= 1
        run(sim, edited, f"read of 0x{R.STORE_DATA:02x}".encode())


def main(sims):
    rows = []
    for args in patterns():
        tape, entry = trial(*args)
        for sim in sims:
            run(sim, tape)
            if not rows:
                faults(sim, tape)
        rows.append(entry)
    check({r["base"] for r in rows} == set(range(14)), "pin bases")
    check({r["trigger"]%10 for r in rows} == set(range(10)), "edge phases")
    check({r["cursor"] for r in rows} >= {1022, 0, 2}, "freeze at wrap")
    return dict(runs=len(rows), clocks=sum(r["clocks"] for r in rows),
                samples=len(rows)*DEPTH, faults=2,
                sha256=sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest(),
                after=sorted({r["after"] for r in rows}),
                example=next(r for r in rows if not r["cursor"]), longest=rows[-1])


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("sim", nargs="+", type=Path)
    print(json.dumps(main(p.parse_args().sim), indent=2))
