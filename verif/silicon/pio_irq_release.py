# When does a program go on after IRQ WAIT? A question for an RP2040.
# Unplug every wire from the Pico first: GPIO 6 and 7 are driven. PIO0 only.
# The script prints readings and checks its controls. It holds no prediction:
# those are in pio_irq_release_expected.txt, written before the first run.
from machine import mem32, freq, disable_irq, enable_irq

B = 0x50200000                  # PIO0
CTRL, FLEVEL, IRQ, FORCE = B, B + 0x0C, B + 0x30, B + 0x34
A, C = 6, 7                     # C: the flag is cleared. A: the next instruction runs.
NOP, SET1 = 0xA042, 0xE001
IRQ_WAIT, WAIT_LOW = 0xC024, 0x2044     # irq wait 4 and wait 0 irq 4


def reg(sm, name):
    return B + 0xC8 + 0x18 * sm + 4 * ("clkdiv", "exec", "shift", "addr", "instr", "pin").index(name)


def stop():
    mem32[CTRL] = 0
    mem32[IRQ] = 0xFF


def load(words):
    for at, word in words.items():
        mem32[B + 0x48 + 4 * at] = word


def setup(sm, start, div, pin=0, shift=0xC0000, top=31, bottom=0):
    mem32[reg(sm, "clkdiv")] = div << 16
    mem32[reg(sm, "exec")] = top << 12 | bottom << 7
    mem32[reg(sm, "shift")] = shift ^ 0x80000000    # a change of the joining empties both queues
    mem32[reg(sm, "shift")] = shift
    mem32[reg(sm, "pin")] = pin
    mem32[CTRL] = 0x10 << sm                        # restart the stopped machine
    mem32[reg(sm, "instr")] = start                 # jmp start


# ---- A, B, C: one tick at a time ------------------------------------------------
def pulse():
    # Restart a slow divider and stop before its second tick.
    key = disable_irq()
    mem32[CTRL] = 0x101
    mem32[CTRL] = 0
    enable_irq(key)


def where():
    return mem32[reg(0, "addr")]


def ticks_to(address):
    for n in range(1, 60):
        pulse()
        if where() == address:
            return n
    return -1


def release(word, delay, held):
    """Ticks from clearing the flag until the instruction after the wait has run."""
    stop()
    load({0: word | delay << 8, 1: NOP, 2: 2})
    setup(0, 0, 60000)
    mem32[FORCE] = 0x10
    for _ in range(1 + held):
        pulse()
    before = where()
    mem32[IRQ] = 0x10
    return before, ticks_to(2)


def frozen(after, force):
    """Ticks left of nop [9] after `after` of them, with NOPs forced in between."""
    stop()
    load({0: NOP | 9 << 8, 1: NOP, 2: 2})
    setup(0, 0, 60000)
    pulse()
    for _ in range(after):
        pulse()
    for word in force:
        mem32[reg(0, "instr")] = word
    return ticks_to(2)


def refill(word):
    """Words waiting for autopull: before, after a tick stopped at `word`, after two."""
    stop()
    load({0: 0x6060, 1: word, 2: NOP, 3: 3})       # out null, 32
    setup(0, 0, 60000, shift=0xE0000)
    mem32[FORCE] = 0x10
    mem32[B + 0x10] = 1
    ticks_to(1)
    pulse()                                         # the word under test has begun
    level = [mem32[FLEVEL] & 15]
    mem32[B + 0x10] = 2
    level.append(mem32[FLEVEL] & 15)
    for _ in range(2):
        pulse()
        level.append(mem32[FLEVEL] & 15)
    return level


# ---- D: at full speed, three machines, a sample of both pins every clock ----------
def edges(word, delay, wait, div):
    """The samples at which the flag is cleared and at which the waiter goes on."""
    stop()
    load({0: 0x4002,                                # in pins, 2
          1: word | delay << 8, 2: SET1, 3: 3,      # the waiter, then pin A high
          8: NOP | wait << 8, 9: 0xD044, 10: 0x100A})   # irq clear 4, pin C high with it
    setup(0, 1, div, pin=1 << 26 | A << 5)
    setup(1, 8, 1, pin=1 << 29 | C << 10)
    setup(2, 0, 1, pin=A << 15, shift=0x80010000, top=0)
    mem32[reg(0, "instr")] = 0xE081                 # set pindirs, 1
    mem32[reg(0, "instr")] = 0xE000                 # set pins, 0
    mem32[reg(1, "pin")] = 1 << 26 | C << 5
    mem32[reg(1, "instr")] = 0xE081
    mem32[reg(1, "instr")] = 0xE000
    mem32[reg(1, "pin")] = 1 << 29 | C << 10
    mem32[reg(0, "instr")] = 1
    mem32[reg(1, "instr")] = 8
    mem32[reg(2, "instr")] = 0
    mem32[FORCE] = 0x10
    mem32[CTRL] = 0x707                             # all three on the same clock
    while mem32[FLEVEL] >> 20 & 15 < 8:
        pass
    mem32[CTRL] = 0
    samples = []
    for _ in range(8):
        w = mem32[B + 0x28]
        samples += [w >> s & 3 for s in range(30, -2, -2)]
    first = [next((i for i, v in enumerate(samples) if v >> bit & 1), -1) for bit in (1, 0)]
    assert samples[0] == 0 and samples[-1] == 3, samples
    return first


def main():
    assert mem32[CTRL] & 15 == 0, "PIO0 is busy: unplug the Pico, plug it in, run again"
    print("# clock", freq())
    pads = [(0x40014004 + 8 * p) for p in (A, C)]
    keep = [mem32[p] for p in pads]
    for p in pads:
        mem32[p] = 6                                # the pin belongs to PIO0
    try:
        for name, word in (("irq-wait", IRQ_WAIT), ("control-wait-low", WAIT_LOW)):
            for delay in (0, 1, 2, 7):
                for held in (0, 1, 3):
                    print("A", name, delay, held, *release(word, delay, held))
        for after in (0, 1, 4, 8):
            for name, words in (("control-none", ()), ("nop", (NOP,)), ("nop-delay-5", (NOP | 5 << 8,)),
                                ("three-nops", (NOP,) * 3)):
                print("B", name, after, frozen(after, words))
        for name, word in (("irq-wait", IRQ_WAIT), ("control-wait-low", WAIT_LOW), ("control-delay", NOP | 9 << 8)):
            print("C", name, *refill(word))
        for name, word in (("irq-wait", IRQ_WAIT), ("control-wait-low", WAIT_LOW)):
            for div in (1, 3):
                for delay in (0, 1, 7):
                    for wait in (0, 1, 2, 3, 4, 5, 15):
                        got = edges(word, delay, wait, div)
                        assert got == edges(word, delay, wait, div), "two runs differ"
                        print("D", name, div, delay, wait, *got)
        print("# done")
    finally:
        stop()
        for p, value in zip(pads, keep):
            mem32[p] = value


main()
