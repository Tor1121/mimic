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
MASK = 0xffffffff
MIN_GAP = 64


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


def pairs(b, record):
    for waiter in (0, 1):
        for kind, first in (("n4", 0xa442), ("n5", 0xa542), ("w0", 0xc024),
                            ("w1", 0xc124), ("w31", 0xdf24)):
            setup(b)
            # Waiter at 0. Its peer starts at 4, clears IRQ4 on t4
            # and begins decrementing X on t5. Both start with X = ~0.
            words = (first, 0x0041, 2, 3, 0xa342, 0xc044, 0x0046, 7)
            for i in range(8):
                b.write(MEM + 4 * i, words[i])
            for sm in (0, 1):
                cmd = CMD0 + 24 * sm
                b.write(cmd, 0xa02b)  # mov x, ~null
                b.write(cmd, 0 if sm == waiter else 4)
            try:
                b.write(CTRL, 0x303)
                b.pause()
            finally:
                b.write(CTRL, 0)
            pcs = (b.read(PC0), b.read(PC1))
            if pcs[waiter] != 1 or pcs[1-waiter] != 6 or b.read(IRQ):
                raise RuntimeError("either loop failed to settle")
            x = xs(b)
            if MASK - max(x) < MIN_GAP:
                raise RuntimeError("insufficient counter advances")
            total = x[waiter] - x[1-waiter]
            if (kind == "n4" and total != 0) or (kind == "n5" and total != 1):
                raise RuntimeError("counter control failed")
            label = "s%d-%s" % (waiter, kind)
            record(label + "-wait", x[waiter])
            record(label + "-peer", x[1-waiter])


def probe(b, record):
    saved = []
    for base in (CLK0, CLK0 + 24):
        saved.append([b.read(base + d) for d in (0, 4, 8, 12, 20)])
    old_debug = b.read(FDEBUG)
    try:
        pairs(b, record)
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
        print("D3K %03d %s %08x" % (count[0], label, value))

    print("D3K RP2040 1")
    probe(b, record)
    print("D3K END %03d" % count[0])


if __name__ == "__main__":
    import machine
    import os
    import time
    board(machine, time, os.uname().machine)
