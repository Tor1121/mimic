# INJECT-DELAY, measured 2026-12-22. Run on idle PIO0, RP2040. No wires.
# Pico W, RP2040, CHIP_ID 20002927, 125 MHz. See pio_inject_delay-2026-12-22.txt.
# Does an immediate NOP discard the delay left by an earlier instruction?
from machine import mem32, freq, disable_irq, enable_irq
import rp2

CTRL = 0x50200000
ADDR = CTRL + 0xd4
INSTR = CTRL + 0xd8


@rp2.asm_pio()
def slow():
    nop() [31]
    nop()


assert mem32[CTRL] & 15 == 0
sm = rp2.StateMachine(0, slow, freq=freq() // 60000)


def pulse():
    # Restart the divider and stop before another 60000 cycles elapse.
    key = disable_irq()
    mem32[CTRL] = 0x101
    mem32[CTRL] = 0
    enable_irq(key)


def trial(action):
    sm.init(slow, freq=freq() // 60000)
    start = mem32[ADDR]
    pulse()
    assert mem32[ADDR] == start + 1
    if action == "restart":
        mem32[CTRL] = 0x10
    elif action == "inject":
        mem32[INSTR] = 0xa042
    assert mem32[ADDR] == start + 1
    pulse()
    return int(mem32[ADDR] == start)


zero = trial("none")
one = trial("restart")
print("delay held, must be 0", zero)
print("delay cleared, must be 1", one)
assert (zero, one) == (0, 1)
print("NOP during delay, 1 means discarded", trial("inject"))
