# SPDX-License-Identifier: Apache-2.0
"""MicroPython on a spare RP2040 after a fresh boot, no wires.

Overwrites all PIO0 instruction words and scratch state on SM0 and
SM1. Use an otherwise idle PIO0, including DMA and interrupts. Readable
configuration and PCs are saved. No GPIO, output, direction or pin mux
writes. Stop both machines together before sampling counters. Reboot
afterwards.
"""

BASE = 0x50200000
CTRL, FDEBUG, FLEVEL, RX0, IRQ, OE, INFO, MEM = 0, 8, 12, 32, 48, 64, 68, 72
CLK0, EXEC0, PC0, CMD0, PC1, CMD1 = 200, 204, 212, 216, 236, 240
NOP, PULL_FREE, MASK, SLOW = 0xa042, 0x8080, 0xffffffff, 62500
MIN_GAP = 64
LENGTHS = (2, 29, 31, 32)
TRIALS = (("none", 0, 1), ("both", 48, 1), ("a", 16, 1), ("b", 32, 1),
          ("aaa", 16, 3), ("bbb", 32, 3))


def setup(b, divider=1, wrap=31, marker=False):
    w = b.write
    w(CTRL, 0)
    w(CTRL, 0x30)
    for sm in (0, 1):
        offset = CLK0 + 24 * sm
        single = marker and sm
        w(offset, divider << 16)
        w(offset + 4, (31 << 12) | (8 << 7) if single else wrap << 12)
        w(offset + 8, 0x800c0000)
        w(offset + 8, 0xc0000)
        w(offset + 20, 5 << 26)  # No side-set.
        w(offset + 16, 8 if single else 0)
    w(IRQ, 0xff)


def xs(b):
    for address in (CMD0, CMD1):
        b.write(address, 0xa0c1)  # mov isr, x
        b.write(address, 0x8000)  # push noblock
    if b.read(FLEVEL) != 0x1010:
        raise RuntimeError("X readout FIFO count")
    return b.read(RX0), b.read(RX0 + 4)


def run_pair(b, mask, count):
    try:
        b.write(CTRL, 0x303)
        for _ in range(count):
            b.pause()
            b.write(CTRL, 3 | mask)
        b.pause()
    finally:
        b.write(CTRL, 0)


def rings(b, record):
    w, r = b.write, b.read
    setup(b)
    for j in range(32):
        w(MEM + 4 * j, PULL_FREE)
    for length in LENGTHS:
        for suffix, mask, count in TRIALS:
            setup(b, wrap=length - 1)
            if r(PC0) or r(PC1):
                raise RuntimeError("unaligned PCs")
            run_pair(b, mask, count)
            a, c = r(PC0), r(PC1)
            if a >= length or c >= length:
                raise RuntimeError("PC outside loop")
            delta = a - c if mask == 32 else c - a
            record("pc%02d-%s" % (length, suffix), delta % length)
            if not mask:
                w(CMD0, (c - 1) % length)
                record("pc%02d-offset" % length, (r(PC1) - r(PC0)) % length)

    setup(b, wrap=0)
    w(MEM, 0x0040)  # jmp x--, 0. Wrap to zero too.
    w(CMD0, 0xe033)  # set x, 19
    w(CMD1, 0xe036)  # set x, 22
    w(CTRL, 0x30)
    a, c = xs(b)
    record("stopped-a", a)
    record("stopped-b", c)
    for suffix, mask, count in TRIALS:
        setup(b, wrap=0)
        w(CMD0, 0xa02b)  # mov x, ~null
        w(CMD1, 0xa02b)
        run_pair(b, mask, count)
        a, c = xs(b)
        if min(MASK - a, MASK - c) < count * MIN_GAP or r(PC0) or r(PC1):
            raise RuntimeError("insufficient counter progress in a one-word loop")
        record("x-" + suffix, (c - a if mask == 32 else a - c) & MASK)


def pulse(b):
    start = b.read(PC1)
    b.pulse()
    if start < 8 or start >= 32 or b.read(PC1) != (start - 7) % 24 + 8:
        raise RuntimeError("need exactly one marker tick")


def timestamps(b, record):
    w, r = b.write, b.read
    setup(b)
    for j in range(8, 32):
        w(MEM + j * 4, PULL_FREE)  # Slow SM1 advances once per accepted pulse.
    w(MEM + 4, 0xe029)  # set x, 9
    w(MEM + 8, 2)       # jmp 2

    def stamp(label):
        value = (r(EXEC0) & 0x80000000) | (r(PC0) << 24)
        record(label, value | ((r(IRQ) & 255) << 16) | (r(CMD0) & 0xffff))

    for name, word, force in (("set", 0xc004, None), ("wait", 0xc024, None),
                              ("nop", 0xc024, NOP), ("irq", 0xc024, 0xc005)):
        setup(b, SLOW, marker=True)
        w(MEM, word)
        tag = name + "-"
        stamp(tag + "initial")
        pulse(b)
        stamp(tag + "issued")
        if force is not None:
            w(CMD0, force)
        stamp(tag + "stopped")
        pulse(b)  # Crucial extra tick with IRQ4 still high.
        stamp(tag + "high")
        w(IRQ, 16)
        stamp(tag + "clear")
        pulse(b)
        stamp(tag + "first")
        pulse(b)
        stamp(tag + "second")

    w(MEM, NOP | (5 << 8))
    for name, change in (("base", None), ("restart", (CTRL, 16)),
                         ("nop", (CMD0, NOP)), ("long", (CMD0, NOP | (31 << 8)))):
        setup(b, SLOW, marker=True)
        pulse(b)
        if r(PC0) != 1:
            raise RuntimeError("initial delay issue")
        if change is not None:
            w(*change)
        for n in range(1, 35):
            pulse(b)
            if r(PC0) != 1:
                break
        if r(PC0) != 2:
            raise RuntimeError("never reached the second instruction")
        record("delay-" + name, n)


def probe(b, record):
    saved = []
    for base in (CLK0, CLK0 + 24):
        saved.append([b.read(base + d) for d in (0, 4, 8, 12, 20)])
    old_debug = b.read(FDEBUG)
    try:
        rings(b, record)
        timestamps(b, record)
    finally:
        b.write(CTRL, 0)
        b.write(IRQ, 0xff)
        setup(b)
        # Clear scratch and restore PCs while side-set and autoshift are off.
        for sm in (0, 1):
            cmd = CMD0 + 24 * sm
            for word in (0xa023, 0xa043, 0xa0e3):  # mov x/y/osr, null
                b.write(cmd, word)
            b.write(cmd, saved[sm][3] & 31)
        b.write(CTRL, 0x30)
        for j in range(32):
            b.write(MEM + j * 4, 0)
        b.write(FDEBUG, 0x03030303 & ~old_debug)
        for sm in (0, 1):
            for index, offset in ((0, 0), (1, 4), (2, 8), (4, 20)):
                b.write(CLK0 + 24 * sm + offset, saved[sm][index])
            after = [b.read(CLK0 + 24 * sm + d) for d in (0, 4, 8, 12, 20)]
            if after != saved[sm]:
                raise RuntimeError("machine configuration changed after cleanup")
        if b.read(CTRL) & 15 or b.read(IRQ) or b.read(FLEVEL) or b.read(OE):
            raise RuntimeError("PIO0 not idle after cleanup")


def board(machine, time, name):
    if "RP2040" not in name.upper():
        raise RuntimeError("RP2040 only")
    mem = machine.mem32
    freq = machine.freq()
    if (mem[0x40000000] >> 12) & 0xffff != 2:
        raise RuntimeError("not RP2040 silicon")

    class Port:
        started = None

        def read(self, offset):
            return mem[BASE + offset] & MASK

        def write(self, offset, value):
            if offset == CTRL and value == 0x303:
                self.started = time.ticks_us()
            mem[BASE + offset] = value & MASK
            if offset == CTRL and not value and self.started is not None:
                start, self.started = self.started, None
                dt = time.ticks_diff(time.ticks_us(), start)
                if dt < 0 or (dt + 1) * freq >= (MASK + 1) * 1000000:
                    raise RuntimeError("counter wrap possible")

        def pause(self):
            start = time.ticks_us()
            time.sleep_us(20)
            dt = time.ticks_diff(time.ticks_us(), start)
            if (dt - 1) * freq < MIN_GAP * 1000000:
                raise RuntimeError("insufficient issue window")

        def pulse(self):
            state = machine.disable_irq()
            try:
                start = time.ticks_us()
                try:
                    mem[BASE] = 0x303
                finally:
                    mem[BASE] = 0
                dt = time.ticks_diff(time.ticks_us(), start)
            finally:
                machine.enable_irq(state)
            # Include one microsecond of timestamp quantisation slack.
            if dt < 0 or (dt + 1) * freq >= SLOW * 1000000:
                raise RuntimeError("enable interval too long")

    b = Port()
    if (b.read(INFO) != 0x200404 or b.read(CTRL) & 15 or b.read(FLEVEL)
            or b.read(IRQ) or b.read(0x12c) or b.read(0x138)
            or b.read(0x130) or b.read(0x13c) or b.read(OE)):
        raise RuntimeError("need idle PIO0 on a fresh boot")
    for i in range(4):
        if b.read(EXEC0 + 24 * i) & 0x80020000:
            raise RuntimeError("pending instruction or sticky drive")
    for gpio in range(30):
        if mem[0x40014004 + 8 * gpio] & 31 == 6:
            raise RuntimeError("GPIO assigned to PIO0")

    count = [0]

    def record(label, value):
        count[0] += 1
        print("D3J %03d %s %08x" % (count[0], label, value))

    print("D3J RP2040 1")
    probe(b, record)
    print("D3J END %03d" % count[0])


if __name__ == "__main__":
    import machine
    import os
    import time
    board(machine, time, os.uname().machine)
