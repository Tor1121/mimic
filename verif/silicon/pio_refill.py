# When does an OUT that empties the OSR get its next word? For a Pico (RP2040).
#
#     mpremote run verif/silicon/pio_refill.py
#
# No wiring, no pin is used. Each program shifts B bits, then N bits with an
# autopull threshold T, and then runs one more kind of instruction. The machine
# is moved one tick at a time and its program counter is read after every tick,
# so a tick spent waiting for the refill shows as a repeated number.
# Prints readings only. Predictions: pio_refill_expected.txt, made by
# refill_rules.py before the first run.
from machine import mem32, disable_irq, enable_irq

B = 0x50200000
SM = B + 0xc8
IM = B + 0x48
TICKS = 12
NOP = 0xa042
NEXT = (0x6044, 0x60f0, NOP, 0x80a0)   # OUT Y,4, OUT EXEC,16, MOV Y,Y, PULL
WORDS = (0xa042a042, 0xa042a042, 0xa042a042, 0xa042a042)


def cases():
    for right in (0, 1):
        for t in (8, 16, 24, 32):
            for b in (0, 3, 7):
                for n in sorted({t - b, min(32, t - b + 1), min(32, t - b + 5), 32 - b, 32}):
                    for dest in (3, 1):           # NULL, X
                        for follow in range(4):
                            yield right, t, b, n, dest, follow


def program(b, n, dest, follow):
    first = 0x6060 | b if b else NOP
    # The last OUT shows whether the machine still finds its data afterwards.
    return (first, 0x6000 | dest << 5 | n & 31, NEXT[follow], 0x6023, 0x0004)


def run(case):
    right, t, b, n, dest, follow = case
    mem32[B] = 16                          # stopped and restarted
    mem32[SM + 20] = 0
    mem32[SM + 4] = 31 << 12
    mem32[SM + 8] = 1 << 31                # joining and back empties both FIFOs
    mem32[SM + 8] = 0
    for j, word in enumerate(program(b, n, dest, follow)):
        mem32[IM + 4*j] = word
    for op in (0xe020, 0xe040, 0xa0e3):    # X, Y and OSR to 0
        mem32[SM + 16] = op
    mem32[B] = 16                          # the OSR counts as empty again
    mem32[SM + 16] = 0                     # JMP 0
    mem32[SM] = 65535 << 16
    mem32[SM + 8] = right << 19 | 1 << 17 | (t & 31) << 25
    for word in WORDS:
        mem32[B + 16] = word
    trace = 0
    for _ in range(TICKS):
        token = disable_irq()
        try:
            mem32[B] = 0x101               # one tick, as in public/reader.py
            mem32[B] = 0
        finally:
            enable_irq(token)
        trace = trace*10 + (mem32[SM + 12] & 31)
    left = mem32[B + 12] & 15
    mem32[SM + 8] = 0
    out = []
    for op in (0xa0c1, 0xa0c2, 0xa0c7):
        mem32[SM + 16] = op
        mem32[SM + 16] = 0x8000
        out.append(mem32[B + 32] & 0xffffffff)
    return trace, left, out


def main():
    print("# refill")
    for k, case in enumerate(cases()):
        for trial in range(2):
            trace, left, out = run(case)
            print(k, trial, "%012d" % trace, left, *out)
    mem32[B] = 0
    print("# done")


if __name__ == "__main__":
    main()
