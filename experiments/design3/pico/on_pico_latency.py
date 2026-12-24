# SPDX-License-Identifier: Apache-2.0
"""MicroPython RP2040 only, with Thumb inline assembler enabled.

    mpremote connect /dev/ttyACM0 run on_pico_latency.py > latency.txt

Use an idle PIO0 after a fresh boot. Replaces instructions 0 and 1,
SM1 scratch state and both machines' settings. No physical pin writes.
"""
BASE = 0x50200000
CTRL, FLEVEL, RX1, IRQ, FORCE, MEM = 0, 12, 36, 48, 52, 72
CLK0, CMD0, CLK1, PC1, CMD1 = 0xc8, 0xd8, 0xe0, 0xec, 0xf0
# Negative control, direct trigger, direct + 1, forced, forced + 1.
TRIALS = ((FORCE, 0, 0), (FORCE, 16, 0), (FORCE, 16, 1),
          (CMD0, 0xc004, 0), (CMD0, 0xc004, 1))


def measure(b, trigger, record, rounds=16):
    w, r = b.write, b.read
    try:
        w(CTRL, 0x30)
        for clk in (CLK0, CLK1):
            w(clk, 1 << 16)
            w(clk + 4, 0x1f000)
            w(clk + 8, 0xc0000)
            w(clk + 20, 0)              # pin writes and side-set disabled
        w(MEM, 0x20c4)                  # wait 1 irq 4
        w(MEM + 4, 0x0041)              # jmp x--, 1
        for n in range(rounds):
            counts = [0] * 5
            for i in range(5):
                k = (i + n) % 5
                reg, value, extra = TRIALS[k]
                w(CTRL, 0x30)
                w(IRQ, 16)
                w(CMD1, 0xa02b)         # mov x, !null
                w(CMD1, 0)              # jmp 0
                w(CTRL, 0x202)          # start SM1 only, reset its divider
                b.pause()
                trigger(reg, value, extra)
                if r(CTRL) & 15 or r(IRQ) & 16 or r(PC1) != int(bool(value)):
                    raise RuntimeError("unstable trigger or stop")
                w(CTRL, 0x20)           # preserve X while clearing any wait
                w(CMD1, 0xa0c1)         # mov isr, x
                w(CMD1, 0x8000)         # push noblock
                if r(FLEVEL) != 0x1000:
                    raise RuntimeError("missing counter")
                counts[k] = (~r(RX1)) & 0xffffffff
            record(n, counts)
    finally:
        w(CTRL, 0x30)
        w(IRQ, 16)
        w(MEM, 0)
        w(MEM + 4, 0)
        for clk in (CLK0, CLK1):
            w(clk + 20, 5 << 26)


def main():
    import machine
    import micropython
    import os
    import time

    class Port:
        def write(self, reg, value):
            machine.mem32[BASE + reg] = value

        def read(self, reg):
            return machine.mem32[BASE + reg] & 0xffffffff

        def pause(self):
            time.sleep_us(20)

    if "RP2040" not in os.uname().machine.upper():
        raise RuntimeError("RP2040 only")
    b = Port()
    if (b.read(0x44) != 0x200404 or b.read(CTRL) & 15 or b.read(FLEVEL)
            or b.read(IRQ) or b.read(0x40) or b.read(0x12c) or b.read(0x138)
            or b.read(0x130) or b.read(0x13c)):
        raise RuntimeError("need an unused PIO0 on a fresh boot")
    for sm in range(4):
        if b.read(0xcc + 24 * sm) & 0x80020000:
            raise RuntimeError("pending PIO0 instruction or sticky output")
    for gpio in range(30):
        if machine.mem32[0x40014004 + 8 * gpio] & 31 == 6:
            raise RuntimeError("a GPIO is assigned to PIO0")

    # Keep the two stores and their spacing entirely out of the interpreter.
    # r0 = trigger register, r1 = trigger word, r2 = CTRL, r3 = 0 (stop).
    @micropython.asm_thumb
    def normal(r0, r1, r2, r3):
        str(r1, [r0, 0])
        nop()
        nop()
        nop()
        nop()
        nop()
        nop()
        nop()
        nop()
        str(r3, [r2, 0])

    @micropython.asm_thumb
    def longer(r0, r1, r2, r3):
        str(r1, [r0, 0])
        nop()
        nop()
        nop()
        nop()
        nop()
        nop()
        nop()
        nop()
        nop()
        str(r3, [r2, 0])

    def trigger(reg, value, extra):
        if (reg, value, extra) not in TRIALS:
            raise ValueError("unexpected trigger")
        pulse = longer if extra else normal
        address = BASE + reg
        state = machine.disable_irq()
        try:
            pulse(address, value, BASE, 0)
        finally:
            machine.enable_irq(state)

    def record(n, counts):
        print("D3T %02d %d %d %d %d %d" % tuple([n] + counts))

    print("D3T RP2040 1")
    measure(b, trigger, record)
    print("D3T END 16")


if __name__ == "__main__":
    main()
