# How old is a pin's level when an instruction reads it? For an RP2040.
# Nothing plugged in but USB: GPIO 6 and 7 are driven. PIO0 only.
# Prints readings. Predictions are in pio_input_age_expected.txt.
from machine import mem32, freq
from time import sleep_us

B = 0x50200000
CTRL, FLEVEL = B, B + 0x0C
A, C = 6, 7
NOP, SET1 = 0xA042, 0xE001


def reg(sm, name):
    return B + 0xC8 + 0x18 * sm + 4 * ("clkdiv", "exec", "shift", "addr", "instr", "pin").index(name)


def setup(sm, start, words, pin, shift=0xC0000, top=31, execctrl=0):
    for at, word in enumerate(words):
        mem32[B + 0x48 + 4 * (start + at)] = word
    mem32[reg(sm, "clkdiv")] = 1 << 16
    mem32[reg(sm, "exec")] = top << 12 | execctrl
    mem32[reg(sm, "shift")] = shift ^ 0x80000000
    mem32[reg(sm, "shift")] = shift
    mem32[reg(sm, "pin")] = pin
    mem32[CTRL] = 0x10 << sm
    for word in (0xE081, 0xE000, 0xE020, 0xE040, 0xA0C3, start):  # drive low, x = y = isr = 0, jmp start
        mem32[reg(sm, "instr")] = word


def run(rise, words):
    """Pin A rises at clock `rise`. The words run from clock 0 on a second
    machine, a third samples both pins. All start on the same clock."""
    mem32[CTRL] = 0
    setup(0, 8, [NOP | (rise - 1) << 8, SET1, 10], 1 << 26 | A << 5)
    setup(1, 16, words, 1 << 26 | C << 5 | A << 15, execctrl=A << 24)
    setup(2, 0, [0x4002], A << 15, shift=0x80010000, top=0)
    mem32[CTRL] = 0x707
    sleep_us(20)
    mem32[CTRL] = 0


def level(kind, rise, at):
    """What the instruction read in clock `at`: 0 or 1."""
    word = {"in": 0x4001, "mov-pins": 0xA020, "jmp-pin": 0x00C0 | 19}[kind]
    # in pins,1 / mov x,pins / jmp pin over the set x,1
    if kind == "jmp-pin":
        words = [NOP | (at - 1) << 8, word, 0xE021, 19]
    else:
        words = [NOP | (at - 1) << 8, word, 18]
    run(rise, words)
    if kind == "in":
        mem32[reg(1, "instr")] = 0x8000                 # push
    else:
        mem32[reg(1, "instr")] = 0xA0C1                 # mov isr, x
        mem32[reg(1, "instr")] = 0x8000
    value = mem32[B + 0x24] & 0xFFFFFFFF
    if kind == "in":
        return value >> 31
    return value & 1 if kind == "mov-pins" else 1 - (value & 1)


def goes_on(word, rise):
    """The samples in which pin A and then pin C, set after the wait, are high."""
    run(rise, [word, SET1, 18])
    samples = []
    for _ in range(8):
        w = mem32[B + 0x28]
        samples += [w >> s & 3 for s in range(30, -2, -2)]
    return [next(i for i, v in enumerate(samples) if v >> bit & 1) for bit in (0, 1)]


def main():
    assert mem32[CTRL] & 15 == 0, "PIO0 is busy: unplug the Pico, plug it in, run again"
    print("# clock", freq())
    pads = [0x40014004 + 8 * p for p in (A, C)]
    keep = [mem32[p] for p in pads]
    for p in pads:
        mem32[p] = 6
    try:
        for rise in (5, 6, 11):
            for kind in ("in", "mov-pins", "jmp-pin"):
                seen = [level(kind, rise, rise + later) for later in range(10)]
                assert seen == [level(kind, rise, rise + later) for later in range(10)], "two runs differ"
                print("read", kind, rise, *seen)
            for name, word in (("gpio", 0x2080 | A), ("pin", 0x20A0)):
                got = goes_on(word, rise)
                assert got == goes_on(word, rise), "two runs differ"
                print("wait", name, rise, *got)
        print("# done")
    finally:
        mem32[CTRL] = 0
        for p, value in zip(pads, keep):
            mem32[p] = value


main()
