# SPDX-License-Identifier: Apache-2.0
"""Exercise the staged E1 model. Validate recorded snapshots and independent edge checks."""
import re
import sys

from source import BASE, require, sha
from vectors import Row, Suite

PICO = BASE.parent / "pico"
PROBES = ("on_pico.py", "check_pico.py", "check_force.py", "check_interactions.py",
          "measured/followup.py")
CAPTURES = {
    "raw.txt": "842d99a4eba66a0d857f26f8a3278cf3727069d3047ff03c98daac94ecedf70d",
    "pico-2026-12-22-extra.txt": "daa309680ec212b804d2e4d1f1cf6e7ae72be4d96d08b8630bee8a583838a594",
    "pico-2026-12-22-d3y.txt": "744587189b69f72253e6336298e0fdd6b726bdcdd3a2dc48be3409263ac3a028",
}
NOP = 0xa042
EXEC = 0x1f000
MEASURED = 0x40
V0 = 0x80


def captures():
    data = {}
    for filename, digest in CAPTURES.items():
        blob = (PICO / "measured/2026-12-22" / filename).read_bytes()
        require(sha(blob) == digest, f"capture changed in {filename}")
        for line in blob.decode().splitlines():
            match = re.fullmatch(r"(D3[XPEY]) (\d{3}) ([\w-]+) ([\da-f]{8})", line)
            if match:
                family, index, name, value = match.groups()
                key = f"{family}/{name}"
                require(key not in data, f"duplicate record {key}")
                data[key] = (int(index), int(value, 16))
    return data


class Board:
    """Only the register interface the frozen Pico scripts use. No GPIO or USB."""

    def __init__(self, script, s):
        self.p, self.s = script, s
        p = script
        self.map = {p.CTRL: 0, p.FLEVEL: 3, p.FDEBUG: 2, p.IRQ: 4, p.FORCE: 5,
                    p.OUT: 7, p.OE: 8}
        for sm in (0, 1):
            off = 0x20 + sm * 16
            self.map[p.TX0 + 4 * sm] = off + 6
            self.map[p.RX0 + 4 * sm] = off + 7
            for k in range(6):
                self.map[p.CLK0 + 24 * sm + 4 * k] = off + k

    def write(self, addr, value):
        p = self.p
        if p.MEM <= addr < p.CLK0:
            require(not addr % 4 and 0 <= value <= 65535, "bad program word")
            self.s.write(0x0f, 0xf00 | ((addr - p.MEM) // 4))
            self.s.config(0x10, value)
        else:
            self.s.config(self.map[addr], value)

    def read(self, addr):
        return self.s.read(self.map[addr])

    def pause(self):
        self.s.ticks(40)


def fifo_indices(b, record):
    # The FIFO loop from check_edges.stopped, separated from the other
    # undocumented encodings. The final zero index is a legal transfer.
    p = b.p
    p.fresh(b)
    for n in range(1, 33):
        i = n % 32
        b.write(p.TX1, 0x31)
        for cmd in (0xa0e3, 0x8080 | i, 0xa0c7, p.PUSH):
            b.write(p.CMD1, cmd)
        before = (b.read(p.FLEVEL) >> 8) & 255
        value = b.read(p.RX1)
        b.write(p.CMD1, 0x8080)
        b.write(p.CMD1, p.PUSH | i)
        record(f"fifo-{i:02d}", (before << 16) | (b.read(p.FLEVEL) & 0xff00) | (value & 255))
        b.write(p.SHIFT1, p.RIGHT | 1 << 31)
        b.write(p.SHIFT1, p.RIGHT)


class Checks(Suite):
    def __init__(self, root):
        super().__init__(root)
        self.literals = []
        self.points = {}

    def read(self, addr, expected=None, pins=0):
        if expected is not None:
            self.literals.append((len(self.rows), addr, expected))
        return super().read(addr, expected, pins)

    def ticks(self, count):
        for _ in range(count):
            self.edge()

    def force(self, word, sm=0):
        self.write(0x24 + sm * 16, word)
        self.edge()

    def begin(self, label, mode, *program):
        self.reset(label)
        self.write(0x6a, mode)
        if program:
            self.program(*program)

    def recorded(self):
        paths = list(sys.path)
        try:
            sys.path[:0] = [str(PICO), str(PICO / "measured")]
            import check_force, check_interactions, followup, on_pico
        finally:
            sys.path[:] = paths
        data = captures()
        b = Board(on_pico, self)
        for family, fn, start, end in (
            ("D3X", check_force.cases, 1, 62),
            ("D3P", check_interactions.branches, 21, 50),
            ("D3Y", followup.irq_side, 1, 24),
            ("D3Y", followup.movements, 25, 44),
            ("D3E", fifo_indices, 110, 141),
        ):
            first = len(self.rows)
            self.begin(family + "/setup", 0xc7)
            indices = []

            def record(name, value):
                nonlocal first
                key = f"{family}/{name}"
                require(key not in self.points, "duplicate sample " + key)
                number, expected = data[key]
                require(value == expected, f"model {key} {value:08x}, capture {expected:08x}")
                indices.append(number)
                self.points[key] = (number, len(self.rows) - 1, expected)
                self.rows[first:] = [Row(key, r.packed) for r in self.rows[first:]]
                first = len(self.rows)

            fn(b, record)
            require(indices == list(range(start, end+1)), f"changed row selection {family} {indices}")
        require(len(self.points) == 168, "wrong snapshot count")

    def options(self):
        self.reset("mode-readback")
        self.read(0x6a, 0)
        for mode in (0xffffffff, 0x20, 1, 2, 4, 8, 16, 64, 128, 0):
            self.write(0x6a, mode)
            self.read(0x6a, mode & 0xdf)

    def interrupts(self):
        # Delayed IRQ WAIT retires on raise. The last poll also costs
        # one issue. A forced IRQ 5 does not replace the saved index 4.
        for cmd in (NOP, 0xc005, 0xc040):
            self.begin(f"irq-paused-{cmd:04x}", MEASURED, 0xc224, 0xe039, 2)
            self.write(0, 0x101)
            self.edge()
            self.read(0x23, 1)
            self.read(0x2d, 0x04022000)
            self.write(0, 0)
            self.force(cmd)
            self.read(0x2d, 0x04022000)
            self.write(0, 0x101)
            self.read(4, 48 if cmd == 0xc005 else 16)
            self.read(0x29, 0)
            self.write(4, 16)
            self.read(0x23, 1)
            self.read(0x2d, 0x22000)
            self.read(0x2d, 0x12000)
            self.read(0x29, 0)
            self.read(0x29, 25)
            self.read(4, 32 if cmd == 0xc005 else 0)

        self.begin("irq-forced-disabled", MEASURED, 0xe039, 1)
        self.force(0xc024)
        self.read(0x21, EXEC)
        self.read(0x23, 0)
        self.read(0x2d, 0x04002000)
        self.force(0xc005)
        self.read(4, 48)
        self.write(0, 0x101)
        self.ticks(4)
        self.read(0x29, 0)
        self.write(4, 16)
        self.read(0x29, 0)
        self.read(0x29, 0)
        self.read(0x29, 25)

        self.begin("relative-irq-sm1", MEASURED, 0xc035, 0xe039, 2)
        self.write(0, 0x202)
        self.edge()
        self.read(4, 0x40)
        self.read(0x33, 1)
        self.read(0x39, 0)
        self.write(4, 0x40)
        self.ticks(2)
        self.read(0x39, 25)

        self.begin("irq-legacy-held", 0, 0xc024, 0xe039, 2)
        self.write(0, 0x101)
        self.edge()
        self.read(4, 16)
        self.read(0x23, 0)
        self.write(4, 16)
        self.read(0x23, 0)
        self.read(0x23, 1)
        self.read(0x29, 25)

        for limit in (0, 1, 4):
            self.begin(f"irq-watchdog-{limit}", MEASURED, 0xc024, 1, 2, 3, 4, 5, 6)
            self.config(0x2e, limit)
            self.config(0x28, 0x400d0000)
            self.write(0, 0x101)
            self.edge()
            for _ in range(limit + 1):
                self.read(0x23, 1)
            self.read(0x23, 6)
            self.read(2, 1 << 28)
            self.read(4, 16)

    def children(self):
        busy = EXEC | (1 << 31)
        for parent in (0xa087, 0x60f0):
            for mode in (0, MEASURED):
                self.begin(f"exec-{parent:04x}-{mode:02x}", mode, parent, 0xe041, 2)
                self.write(0x26, 0x20c2)  # WAIT 1 IRQ 2
                self.force(0x80a0)
                self.write(0, 0x101)
                self.read(0x21, EXEC)      # before parent
                self.read(0x21, EXEC)      # child pending but untried
                self.read(0x21, busy if mode else EXEC)
                self.read(0x24, 0xe041 if mode else 0x20c2)
                self.read(0x23, 1)
                self.write(5, 4)
                self.read(0x21, busy if mode else EXEC)
                self.read(0x21, EXEC)
                self.read(0x2a, 1)
                self.read(4, 0)

                self.begin(f"disabled-{parent:04x}-{mode:02x}", mode, 0xe041, 1)
                self.write(0x26, 0xe035)
                self.force(0x80a0)
                self.write(0x24, parent)
                self.read(0x21, busy)      # forced parent
                self.read(0x21, busy if mode else EXEC)
                self.read(0x29, 21 if mode else 0)
                self.read(0x2a, 0)
                self.write(0, 0x101)
                self.edge()
                self.read(0x29, 21)
                self.read(0x2a, 1)

        # A blocked child must not survive its own watchdog fault.
        for limit in (0, 1):
            self.begin(f"child-watchdog-{limit}", MEASURED, 0xa087, 1, 2, 3, 4, 5, 6)
            self.config(0x2e, limit)
            self.config(0x28, 0x400d0000)
            self.write(0x26, 0x20c2)
            self.force(0x80a0)
            self.write(0, 0x101)
            self.ticks(2)
            self.read(0x21, busy if limit else EXEC)
            self.read(0x21, EXEC)
            self.read(0x23, 6)
            self.read(2, 1 << 28)

        # Control for a stalled ordinary instruction without an EXEC.
        self.begin("ordinary-wait", MEASURED, 0x20c2, 1)
        self.write(0, 0x101)
        self.ticks(2)
        self.read(0x21, EXEC)
        self.write(0x24, NOP)
        self.read(0x21, busy)
        self.read(0x21, EXEC)

    def delays(self):
        for mode, cnt in ((0, 7), (4, 0), (MEASURED, 3), (MEASURED | 4, 3)):
            self.begin(f"delay-{mode:02x}", mode, 0xe321, 0xe042, 2)
            self.write(0, 0x101)
            self.write(0, 0)              # SET X,1 [3] on the disable edge
            self.read(0x2d, 0x32000)
            self.force(NOP | 0x700)
            self.read(0x2d, cnt << 16 | 0x2000)
            self.write(0, 0x101)
            for _ in range(cnt + 1):
                self.read(0x2a, 0)
            self.read(0x2a, 2)

    def extensions(self):
        # The mode bits are independent. Keep the legacy interpretation
        # of immediate pin and direction operations in the truth table.
        for mode in (1, 1 | MEASURED, 1 | V0, 1 | MEASURED | V0):
            self.begin(f"mov-pins-and-dirs-{mode:02x}", mode)
            self.read(0x21, EXEC)
            self.config(0x25, 2 << 26 | 2 << 20)
            self.config(0x21, EXEC | 2 << 19 | 1 << 18)
            self.force(0xe003)          # SET PINS, 3 is unconditional
            self.write(0x26, 2)
            self.force(0x80a0)
            self.force(0xa007)          # MOV PINS, OSR with enable clear
            self.read(7, 3 if mode & MEASURED else 2)
            self.force(0xa067)          # MOV PINDIRS, OSR
            self.read(8, 0 if mode & V0 else 2)
            self.force(0x6004)          # OUT PINS, 4 with enable clear
            self.read(7, 3 if mode & MEASURED else 2)

            self.begin(f"wait-jmppin-{mode:02x}", mode)
            self.force(0x20e0)
            self.read(0x21, EXEC if mode & V0 else 0x80000000 | EXEC)
            self.write(0, 0x10)
            self.force(0x2080)          # WAIT 1 GPIO 0 remains blocking
            self.read(0x21, 0x80000000 | EXEC)

        for measured in (0, MEASURED):
            for peek in (0, 1):
                for i in (0, 1, 31):
                    self.begin(f"fifo-{measured:02x}-peek{peek}-{i}", measured)
                    self.config(0x28, peek << 31)
                    self.write(0x26, 0xfe102345)
                    self.force(0x80a0 | i)
                    transfer = i == 0 or (measured and not peek)
                    sees = transfer or (peek and i == 1)
                    tx = 0 if transfer else 1
                    self.read(0x2c, 0xfe102345 if sees else 0)
                    self.read(3, tx)
                    self.force(0xa0cb)   # MOV ISR, !NULL
                    self.force(0x8020 | i)
                    self.read(3, tx + (16 if transfer else 0))
                    self.read(0x27, 0xffffffff if transfer else 0)

    def boundaries(self):
        busy = EXEC | (1 << 31)
        self.begin("clear-stopped-child", MEASURED, 0xa087, 1)
        self.write(0x26, 0x20c2)
        self.force(0x80a0)
        self.write(0, 0x101)
        self.ticks(3)
        self.write(0, 0)
        self.ticks(2)
        self.read(0x21, busy)
        self.write(0, 0x10)
        self.read(0x21, EXEC)

        self.begin("forced-budget", MEASURED)
        self.config(0x2e, 1)
        self.config(0x28, 0x400d0000)
        self.write(0x24, 0x20c0)
        self.read(0x21, busy)
        self.read(0x21, busy)
        self.read(0x21, EXEC)
        self.read(0x23, 6)
        self.read(2, 1 << 28)

        for mode in (0, MEASURED):
            self.begin(f"pull-with-watchdog-{mode}", mode)
            self.config(0x2e, 0)
            self.config(0x28, 0x400d0000)
            self.force(0x80a0)
            self.ticks(3)
            self.read(0x21, busy)
            self.read(0x23, 0)
            self.read(2, 1 << 24)

            self.begin(f"force-pending-{mode}", mode, 0xe321, 1)
            self.write(0, 0x101)
            self.write(0, 0)
            self.write(0x24, NOP)
            self.read(0x2d, 0x0a002000 | (0x30000 if mode else 0))
            self.read(0x2d, 0x2000 | (0x30000 if mode else 0))

        self.begin("legacy-first-stall", 0, 0xc024, 1, 2, 3, 4, 5, 6)
        self.config(0x2e, 0)
        self.config(0x28, 0x400d0000)
        self.write(0, 0x101)
        self.edge()
        self.read(0x23, 6)
        self.read(2, 1 << 28)

    def groups(self):
        self.options()
        self.interrupts()
        self.extensions()
        self.children()
        self.delays()
        self.boundaries()
        self.recorded()
        require(len(self.rows) == 11671 and len(self.literals) == 269, "edge coverage changed")
        return self.rows


def generate(root):
    suite = Checks(root)
    rows = suite.groups()
    vectors = "".join(r.hex() for r in rows).encode()
    anchors = {"captured": suite.points, "literal_reads": suite.literals}
    return rows, vectors, anchors
