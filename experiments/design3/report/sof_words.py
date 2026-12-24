"""Run every frame number through the real PIO generator on the RTL.

Only SM1 runs. Read the token via RXF and request the very same page
that the receiver normally requests at the end of a transaction.
This test skips idle line time, USB transmission and report transfer.
"""
from hashlib import sha256
from json import dumps
from pathlib import Path
import subprocess
import sys

from mimic import isa, regs
from bench import sof_token
from challenge import RECORD, setup
from relay import DM, DP
from repeat import image, receiver

IDLE = RECORD.pack(8, 0, 0, 0, 0, 0, 0)
FIRST = 2046


def install(host):
    programs, pages = image("sof")
    host.coder_config(nrzi=True, stuff=6, pair=DM)
    host.pin_match({DM: 1, DP: 1})
    host.pin_match({DM: 0, DP: 0}, second=True)
    receiver(host, programs, FIRST)
    for number, name in pages.items():
        if number >= 8:
            host.store_page(number, programs[name])
    host.enable_in_sync(2)


def word(number):
    return 0x80 | sum(bit << (8 + i) for i, bit in enumerate(sof_token(number)))


def read(reg, value):
    return RECORD.pack(8, 0, 12, reg, value, 0, 0)


def write(reg, value):
    return RECORD.pack(8, 0, 2, reg, value, 0, 0)


def run(simulator, count=2051):
    assert count >= 4
    trace = bytearray(setup(install))
    expected = set()
    for i in range(count):
        frame = (FIRST + i) % 2048
        if i:
            if i % 2:
                # A good packet consumes the count before checking CRC.
                # Early rejection leaves this field and its tag intact.
                trace.extend(write(regs.sm_reg(1, regs.SM_INSTR), isa.encode_out(isa.OUT_X, 7)))
                trace.extend(IDLE * 3)
                trace.extend(write(regs.IRQ_FORCE, 1))
            trace.extend(write(regs.PAGE_LOAD, (1 << 8) | 8))
        # SM1 samples IRQ0 at the start of page 8 and does not
        # proceed until cleanup lowers the flags.
        trace.extend(IDLE * 130)
        trace.extend(write(regs.IRQ, 1))
        trace.extend(IDLE * 734)
        trace.extend(read(regs.PAGE_LOAD, 0))
        trace.extend(read(regs.FLEVEL, 1 << 12))
        token = word(frame)
        if i == 2:
            wrong = trace + read(regs.sm_reg(1, regs.SM_RXF), token ^ (1 << 27))
        trace.extend(read(regs.sm_reg(1, regs.SM_RXF), token))
        trace.extend(read(regs.FLEVEL, 0))
        trace.extend(read(regs.IRQ, 0))
        # Substitute for SM3 raising and SM2 lowering IRQ 1. SM1
        # restores its tagged OSR and then advances to the RX page.
        trace.extend(write(regs.IRQ_FORCE, 2))
        trace.extend(IDLE * 8)
        trace.extend(write(regs.IRQ, 2))
        trace.extend(IDLE * 450)
        trace.extend(read(regs.IRQ, 32))
        trace.extend(write(regs.IRQ, 32))
        expected.add(token)
    clocks = len(trace) // RECORD.size
    assert len(expected) == min(count, 2048)
    result = subprocess.run([simulator], input=trace, stdout=subprocess.PIPE, check=False)
    assert result.returncode == 0 and result.stdout == f"{clocks} clocks identical\n".encode(), result.stdout
    control = subprocess.run([simulator], input=wrong, stdout=subprocess.PIPE, check=False)
    assert control.returncode == 1 and b"read of" in control.stdout
    print(dumps(dict(frames=count, distinct=len(expected), first=FIRST, last=frame, clocks=clocks,
                     trace=sha256(trace).hexdigest(), flipped_crc=control.stdout.decode().strip(),
                     simulator=sha256(Path(simulator).read_bytes()).hexdigest()), indent=2))


if __name__ == "__main__":
    run(sys.argv[1], *(int(arg) for arg in sys.argv[2:]))
