# SPDX-License-Identifier: Apache-2.0
"""Exhaustive physical-symbol check of all SOF tokens on the core RTL.

The regular generator and transmitter run together. To compress idle
time, disable SM0 and SM3 and manually re-enter two ordinary pages
after every SOF. timed_check.py tests the unmodified poll schedule.
"""
from collections import Counter
from hashlib import sha256
from json import dumps
from pathlib import Path
import subprocess
import sys

from mimic import regs, isa
from bench import _drive, sof_token
from challenge import RECORD, setup
from repeat import arm
from sof_words import FIRST


def install(host):
    arm(host, cadence="sof", first_frame=FIRST)
    host.set_enabled(0b1001, False)


def send(reg=0, data=0, flags=0):
    return RECORD.pack(8, 0, flags, reg, data, 8, 0)


def write(reg, data):
    return send(reg, data, 2)


def expect(reg, data):
    return send(reg, data, 12)


IDLE = send()


def restart(trace, consume_count):
    # The last clock of J disabled SM2 before it could move on to IN.
    # Return it to the same SOF page via the host port. The real
    # driver would enter that page again through arm_poll.exchange.
    trace.extend(write(regs.PAGE_LOAD, (2 << 8) | 5))
    # SM1 finishes the fixed delay, releases IN and pages in RX.
    trace.extend(IDLE * 325)
    trace.extend(expect(regs.PAGE_LOAD, 0))
    trace.extend(expect(regs.IRQ, 32))
    trace.extend(write(regs.IRQ, 32))
    if consume_count:
        trace.extend(write(regs.sm_reg(1, regs.SM_INSTR), isa.encode_out(isa.OUT_X, 7)))
        trace.extend(IDLE * 3)
        trace.extend(write(regs.IRQ_FORCE, 1))
    trace.extend(write(regs.PAGE_LOAD, (1 << 8) | 8))
    trace.extend(write(regs.CTRL, 6))


def send_frame(trace, levels):
    # Supply the timer's interrupt and predict the next enable and
    # line levels on each edge, including the two clocks of idle J.
    trace.extend(write(regs.IRQ_FORCE, 2))
    trace.extend(IDLE * 9)
    trace.extend(RECORD.pack(8, 0, 0, 0, 0, 8, 12))
    for line, following in zip(levels, levels[1:]):
        trace.extend(RECORD.pack(line << 2, 0, 0, 0, 0, following << 2, 12))
    assert levels[-1] == 2
    trace.extend(write(regs.CTRL, 2))


def run(simulator, count=2048):
    assert 4 <= count <= 2048
    trace = bytearray(setup(install))
    histogram = Counter()
    emissions = set()
    for i in range(count):
        if i:
            restart(trace, i % 2)
        # Enough for four page loads and the longest software CRC5.
        trace.extend(IDLE * 130)
        trace.extend(write(regs.IRQ, 1))
        trace.extend(IDLE * 734)
        trace.extend(expect(regs.PAGE_LOAD, 0))
        trace.extend(expect(regs.FLEVEL, 1 << 16))
        trace.extend(expect(regs.IRQ, 0))
        number = (FIRST + i) % 2048
        levels = bytes([2] + _drive(sof_token(number)))
        assert (len(levels) - 142) % 4 == 0
        histogram[(len(levels) - 142) // 4] += 1
        emissions.add(levels)
        send_frame(trace, levels)
        if i == 1:
            # Deliberately predict the opposite physical pair for one
            # clock in the data field, preserving output enables.
            wrong = trace.copy()
            wrong[-40 * RECORD.size + 10] ^= 12
    assert len(emissions) == count
    clocks = len(trace) // RECORD.size
    result = subprocess.run([simulator], input=trace, stdout=subprocess.PIPE, check=False)
    assert result.returncode == 0 and result.stdout == f"{clocks} clocks identical\n".encode(), result.stdout
    bad = subprocess.run([simulator], input=wrong, stdout=subprocess.PIPE, check=False)
    assert bad.returncode == 1 and b"enables" in bad.stdout
    print(dumps(dict(frames=count, distinct=len(emissions), first=FIRST, last=number,
                     inserted_bits=histogram, clocks=clocks, trace=sha256(trace).hexdigest(),
                     flipped_symbol=bad.stdout.decode().strip(),
                     simulator=sha256(Path(simulator).read_bytes()).hexdigest()), indent=2))


if __name__ == "__main__":
    run(sys.argv[1], *(int(arg) for arg in sys.argv[2:]))
