# Reconstructed from the owner's description of the manual run on
# December 22, 2026. See pio_txstall-2026-12-22.txt for the supplied output.
# Run on an idle RP2040 board. No wires required.
import time
import rp2
from machine import mem32

FDEBUG = 0x50200008
TXSTALL0 = 1 << 24


@rp2.asm_pio()
def nonblocking():
    pull(ifempty, noblock)


@rp2.asm_pio()
def blocking():
    pull(block)


@rp2.asm_pio()
def control():
    nop()


def run(program, ready=False):
    sm = rp2.StateMachine(0, program, freq=2_000_000)
    sm.active(0)
    assert sm.tx_fifo() == 0
    if ready:
        sm.put(1)
    mem32[FDEBUG] = TXSTALL0  # write one to clear only SM0's flag
    before = int(bool(mem32[FDEBUG] & TXSTALL0))
    sm.active(1)
    time.sleep_ms(1)
    sm.active(0)
    after = int(bool(mem32[FDEBUG] & TXSTALL0))
    return before, after


print("noblock TXSTALL =", run(nonblocking)[1])
print("block TXSTALL =", run(blocking)[1])
print()
for name, program, ready in (("no pull", control, False),
                             ("noblock, data ready", nonblocking, True),
                             ("noblock, empty", nonblocking, False)):
    cleared, ran = run(program, ready)
    print(name, "| after clearing:", cleared, "| after running:", ran)
