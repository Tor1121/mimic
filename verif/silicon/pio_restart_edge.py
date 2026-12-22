# RESTART-EDGE, measured 2026-12-22. Use an idle PIO0 on RP2040, no wires.
# Pico W, RP2040, CHIP_ID 20002927, 125 MHz. See pio_restart_edge-2026-12-22.txt.
# Two identical two-word loops run every system clock. A restart which
# cancels one issue leaves that machine one instruction behind forever.
# The control write stops both together so the two PC reads cannot race.
import time
import rp2
from machine import mem32, freq

CTRL = 0x50200000
ADDR0 = CTRL + 0xd4
ADDR1 = ADDR0 + 0x18


@rp2.asm_pio()
def loop():
    wrap_target()
    pull(noblock)
    pull(noblock)
    wrap()


assert mem32[CTRL] & 15 == 0
a = rp2.StateMachine(0, loop, freq=freq())
b = rp2.StateMachine(1, loop, freq=freq())
start = mem32[ADDR0]


def different():
    return int(mem32[ADDR0] != mem32[ADDR1])


def trial(mask):
    a.init(loop, freq=freq())
    b.init(loop, freq=freq())
    assert different() == 0
    mem32[CTRL] = 0x303      # enable both and align the dividers
    time.sleep_us(10)
    mem32[CTRL] = 3 | mask   # leave both enabled throughout
    time.sleep_us(10)
    mem32[CTRL] = 0
    return different()


zero = trial(0)
print("neither restarted, must be 0", zero)
assert zero == 0
# Move just one PC to the other address while both are stopped.
target = start + int(mem32[ADDR1] == start)
mem32[CTRL + 0xd8] = target  # unconditional JMP through SM0_INSTR
one = different()
print("deliberate PC offset, must be 1", one)
assert one == 1
print("only SM0 restarted, 0 means both advanced", trial(0x10))
print("only SM1 restarted, 0 means both advanced", trial(0x20))
