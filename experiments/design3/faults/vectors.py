# SPDX-License-Identifier: Apache-2.0
"""Make independent bus/pad assertions using the unmodified D2 reference model."""
from dataclasses import dataclass
from pathlib import Path
import sys

from inventory import require, sha


@dataclass(frozen=True)
class Row:
    case: str
    packed: int

    def hex(self):
        return "%032x\n" % self.packed

    def context(self):
        return {"case": self.case, "row": "%032x" % self.packed}


class Suite:
    def __init__(self, root):
        sys.path.insert(0, str(root / "sw"))
        try:
            from mimic import store
        finally:
            sys.path.pop(0)
        require(Path(store.__file__).resolve().is_relative_to(root), "wrong Python model")
        self.model = store.MimicStore()
        self.rows = []

    def reset(self, name):
        self.case = name
        self.model.reset()
        self.addr = self.data = 0
        self.rows.extend([Row(name, 0)] * 2)

    def edge(self, request=None, pins=0):
        if request:
            self.addr = request[1]
            if request[0] == "w":
                self.data = request[2]
        write = request and request[0] == "w"
        read = request and request[0] == "r"
        m = self.model
        value = m.step(pins, request)
        require(read == (value is not None) or request is None and value is None, "read validity")
        row = 0
        for width, field in ((1, 1), (1, bool(write)), (1, bool(read)), (7, self.addr),
                             (32, self.data), (16, pins), (32, value or 0),
                             (16, m.pads_out), (8, m.pads_oe), (8, m.intr() & 255),
                             (1, m.host_irq())):
            require(0 <= field < 1 << width, "field does not fit")
            row = row << width | field
        self.rows.append(Row(self.case, row))
        return value

    def write(self, addr, data, *, spaced=False):
        self.edge(("w", addr, data))
        # Leave two idle clocks following every sequenced write.
        if spaced:
            self.edge()
            self.edge()

    def config(self, addr, data):
        self.write(addr, data, spaced=True)

    def read(self, addr, expected=None, pins=0):
        got = self.edge(("r", addr), pins)
        if expected is not None:
            require(got == expected,
                    f"{self.case} clock {len(self.rows)}, reg {addr:02x} got {got:x}, want {expected:x}")
        return got

    def program(self, *words):
        self.write(0x0f, 0xf00)
        for word in words:
            self.config(0x10, word)

    def groups(self):
        self.bus()
        self.force()
        self.watchdog()
        self.overlays()
        self.coder()
        self.pages()
        return self.rows

    def bus(self):
        self.reset("first-read")
        self.read(0x21, 0x1f000)
        self.reset("reset-policy")
        self.read(0x6b, 0)
        self.reset("reset-options")
        self.read(0x6a, 0)
        self.read(0x0d, 0)
        self.write(0x05, 0x81)
        self.read(0x0d, 0x810000, pins=0x1379)
        self.read(0x0d, 0x810000, pins=0x5623)
        self.read(0x0d, 0x811379)
        self.write(0x6a, 8)
        self.read(0x0d, 0)
        self.config(0x06, 0x5555)
        self.read(0x0d, 0x5555, pins=0xffff)
        self.read(0x0d, 0)
        self.read(0x0d, 0xaaaa)
        self.write(0x6a, 0x18)
        self.read(0x0d, 0, pins=0x5555)
        self.read(0x0d, 0x5555)
        self.read(0x0d, 0)
        self.reset("decode")
        self.config(0x21, 0xfe0000)
        self.read(0x21, 0)
        self.write(0x6a, 0xffffffff)
        self.read(0x6a, 0x3f)
        self.read(0x6b, 0)
        for i in range(4):
            addr = 0x21 + 16*i
            field = (0x11 + 7*i) << 17
            self.config(addr, field | 2)
            self.read(addr, field | 2)
        for i in range(4):
            self.read(0x21 + 16*i, (0x11 + 7*i) << 17 | 2)
        self.write(0x6a, 0x21)
        self.read(0x21, 0x220002)
        self.config(0x22, 0xcc0000)
        self.read(0x21, 0x220002)
        self.config(0x11, 0)
        self.read(0x21, 0x220002)
        self.write(0x6a, 0x20)
        self.read(0x21, 2)
        self.write(0x6a, 1)
        self.read(0x31, 2)
        self.read(0x6a, 1)
        self.write(0x6b, 1)
        self.read(0x6b, 1)
        self.read(0x6a, 1)
        self.write(0x6b, 2)
        self.read(0x6b, 0)
        self.read(0x6a, 1)

    def force(self):
        self.reset("old-force")
        self.write(0x24, 0xe321)                    # SET X,1 [3]
        self.read(0x29, 0)
        self.read(0x29, 1)
        self.read(0x2d, 0x32000)
        self.write(0x24, 0xa059)                    # reserved operation 3 on X
        self.edge()
        self.read(0x2a, 1)
        self.write(0x6a, 6)
        for ins, value in ((0xa059, 0x7fffffff), (0xa049, 0xfffffffe),
                           (0xa051, 0x80000000), (0xa041, 1)):
            self.write(0x24, ins | 0x0300)
            self.edge()
            self.read(0x2a, value)
            self.read(0x2d, 0x2000)
        self.reset("delayed-fetch")
        self.program(0xe121, 0xe242, 0x0000)
        self.write(0, 0x101)
        for _ in range(10):
            self.read(0x2d)
        self.read(0x29, 1)
        self.read(0x2a, 2)
        self.reset("direct")
        self.program(0xe431, 0xe05a, 0x0001)
        self.write(0x6a, 0x20)
        for machine in range(4):
            adr = 0x20 + machine * 16
            self.write(adr + 4, 0xe720 | (machine + 1))
            self.read(adr + 9, machine + 1)
            self.read(adr + 3, 0)
            self.read(adr + 4, 0xe431)
            self.read(adr + 13, 0x80002000)
        self.write(0, 0x101)
        self.edge()
        self.write(0x24, 0xa042)                    # direct NOP pauses delay
        self.read(0x2d, 0x80042000)
        self.read(0x23, 1)
        self.write(0x24, 0x0002)
        self.read(0x23, 2)
        self.read(0x2d, 0x80002000)
        self.reset("blocked")
        self.program(0xe12d, 0x0000)
        self.write(0x6a, 0x20)
        self.write(0x24, 0x20c2)                    # WAIT 1 IRQ 2
        self.read(0x21, 0x8001f000)
        self.read(0x24, 0xe12d)
        self.read(0x2d, 0x8a002000)
        self.write(0x24, 0xe033)
        self.read(0x29, 19)
        self.read(0x21, 0x1f000)
        self.write(0x24, 0x20c2)
        self.write(0x05, 4)
        self.edge()
        self.read(0x21, 0x1f000)
        self.read(4, 0)
        self.reset("child")
        self.program(0xa081, 0xe048, 0x0001)         # MOV EXEC,X
        self.write(0x6a, 0x20)
        self.write(0x26, 0xe733)
        self.write(0x24, 0x80a0)                    # PULL
        self.write(0x24, 0x6020)                    # OUT X,32
        self.write(0, 0x101)
        self.edge()
        self.write(0x24, 0xa042)                    # child must remain pending
        self.read(0x2d, 0x82002000)
        self.read(0x29, 19)
        self.read(0x23, 1)
        self.read(0x2d, 0x80052000)
        self.reset("direct-child")
        self.program(0xe040, 0)
        self.write(0x6a, 0x20)
        self.write(0x26, 0xe033)
        self.write(0x24, 0x80a0)
        self.write(0x24, 0x60f0)                    # OUT EXEC,16
        self.read(0x2d, 0x82001000)
        self.write(0, 0x101)
        self.edge()
        self.read(0x29, 19)
        self.reset("irq")
        self.program(0xc020, 0xe021, 0x0002)         # IRQ WAIT 0
        self.write(0x6a, 0x20)
        self.write(0, 0x101)
        self.edge()
        self.read(4, 1)
        self.write(0x24, 0xc001)                    # IRQ 1, do not reuse old phase
        self.read(4, 3)
        self.read(0x2d, 0x84002000)
        self.write(4, 1)
        self.edge()
        self.read(0x23, 1)
        self.read(0x29, 1)
        self.read(4, 2)

    def watchdog(self):
        # Distinguish direct issue from inheriting a previous WAIT's budget.
        for limit in (0, 1, 2, 4):
            self.reset("budget-" + str(limit + 1))
            self.config(0x2e, limit)
            self.config(0x28, 0x400d0000)           # vector 6, exact mode
            self.write(0x6a, 0x20)
            self.write(0x24, 0x20c0)
            for i in range(6):
                self.read(0x23, 0 if i < limit else 6)
            self.read(2, 1 << 28)
        for cmd in (0x0000, 0xa042, 0xa081):
            self.reset("budget-replace-%04x" % cmd)
            self.program(0x20c0, 0x0001)
            self.config(0x2e, 3)
            self.config(0x28, 0x400d0000)
            self.write(0x6a, 0x20)
            self.write(0x24, 0x20c2)
            self.edge()
            self.write(0x24, cmd)
            self.write(0, 0x101)
            for _ in range(7):
                self.read(2)
        self.reset("budget-block")
        self.program(0x20c0, 0)
        self.config(0x2e, 2)
        self.config(0x28, 0x400d0000)
        self.write(0x6a, 0x20)
        self.write(0x24, 0x80a0)
        self.read(2, 0x01000000)
        self.write(0x26, 0x100)
        self.edge()
        self.write(0, 0x101)
        for _ in range(6):
            self.read(0x23)
        self.read(2, 0x11000000)

    def overlays(self):
        self.reset("overlay")
        self.write(0x6a, 0x21)
        self.config(0x25, 4 << 26)
        self.config(0x35, 4 << 26 | 8 << 20)
        self.config(0x31, 7 << 19 | 3 << 17)
        self.write(0x34, 0xe005)
        self.write(0x24, 0xe00e)
        self.read(7, 5)
        self.write(0x34, 0xe08b)
        self.write(0x24, 0xe000)
        self.read(7, 0)
        self.write(0x24, 0xe081)
        self.read(8, 11)
        for data, n, dirs in ((0x8c, 8, False), (0x04, 8, False),
                              (0x88, 7, True), (0xb6, 8, True),
                              (0x82, 32, False), (0x00, 32, True)):
            self.write(0x36, data)
            self.write(0x34, 0x80a0)
            self.write(0x34, (0x6080 if dirs else 0x6000) | (n & 31))
            self.write(0x24, 0xe00f)
            self.write(0x24, 0xe08f)
            self.read(7)
            self.read(8)
        self.write(0x34, 0xe00c)
        self.write(0x34, 0x20c0)
        self.write(0x24, 0xe003)
        self.read(7, 0x8c)  # SET changes the low nibble only
        self.write(0, 0x20)
        self.write(0x24, 0xe003)
        self.read(7, 0x83)
        self.reset("left-out")
        self.write(0x6a, 0x21)
        self.config(0x31, 3 << 19 | 3 << 17)
        self.config(0x32, 0)
        self.config(0x35, 5 << 26 | 5 << 20 | 2 << 5 | 1)
        self.config(0x25, 5 << 26 | 1 << 5)
        self.write(0x34, 0xe009)
        self.write(0x36, 0x50300008)
        self.write(0x34, 0x80a0)
        self.write(0x34, 0x6005)
        self.read(7, 20)
        self.write(0x24, 0xe00f)
        self.read(7, 20)
        self.write(0x34, 0x6005)
        self.write(0x24, 0xe00f)
        self.read(7, 30)
        self.reset("stall-out")
        self.write(0x6a, 0x21)
        self.config(0x31, 3 << 17)
        self.config(0x32, 1 << 17)                 # empty OSR, autopull left
        self.config(0x35, 5 << 26 | 8 << 20 | 1 << 5)
        self.write(0x34, 0xe009)
        self.write(0x34, 0x6005)                  # stalls repeatedly
        self.read(7, 18)
        self.write(0x24, 0xe000)
        self.read(7, 18)
        self.write(0x36, 0x08000000)
        self.edge()
        self.edge()
        self.read(7, 1)

    def coder(self):
        self.reset("rx-attached")
        self.config(0x1a, 0x420)
        self.config(0x28, 1 << 14)
        self.write(0x6a, 0x20)
        self.write(0x24, 0x4001)
        self.read(0x21, 0x8001f000)
        for sel in (0, 1, 2):
            self.reset("coded-" + str(sel))
            self.write(0x6a, 0x21)
            self.program(0x6001, 0xe02a, 0x0002)
            self.config(0x25, 5 << 26 | 2 << 20 | 2 << 5)
            self.config(0x28, 1 << 14)
            self.config(0x1a, 0x400)
            self.config(0x21, sel << 19 | 3 << 17 | 0x1f000)
            self.write(0x24, 0xe09f)
            self.config(0x25, 5 << 26 | 2 << 20)
            self.write(0x24, 0xe09f)
            self.write(0x24, 0xe007)
            self.write(0x24, 0xe021)
            self.write(0x24, 0xa0e1)              # MOV OSR,X
            self.write(0, 0x101)
            for _ in range(4):
                self.read(7)

    def pages(self):
        for fair in (0, 1):
            self.reset("repeat-" + ("round" if fair else "fixed"))
            self.write(0x6b, fair)
            self.write(0x6a, 0x20)
            self.write(0x1b, 0)
            for i in range(32):                    # all page fetches initialized
                self.write(0x1c, 0xe000 if not i else 0)
            self.program(0xe000)
            for sm in range(4):
                self.config(0x25 + sm*16, 5 << 26 | 27 << 5)
                self.config(0x28 + sm*16, 1 << 29)
            self.write(0, 0xf0f)
            self.edge()
            # PAGE_LOAD reads are in the store window. The engine can
            # issue a word on the same edge. Each bit falls for one tick.
            for i in range(5 * 99 + 1):
                released = 1 << ((i//99 - 1) % (4 if fair else 2)) if i and i % 99 == 0 else 0
                self.read(0x1d, 15 ^ released)
        self.reset("held-injection")
        self.write(0x6a, 0x20)
        self.write(0x1b, 0)
        for _ in range(32):
            self.write(0x1c, 0)
        self.write(0x1d, 0x200)
        self.write(0x44, 0xe02f)
        self.read(0x49, 0)
        self.read(0x49, 15)
        self.reset("sparse")
        self.write(0x6b, 1)
        self.write(0x1b, 0)
        for _ in range(32):
            self.write(0x1c, 0)
        for sm in (2, 1, 3):
            self.write(0x1d, sm << 8)
        events = []
        for i in range(315):
            value = self.read(0x1d)
            if not events or value != events[-1]:
                events.append(value)
        require(events == [14, 10, 2, 0], f"sparse grants {events}")


def generate(root, path):
    rows = Suite(root).groups()
    payload = "".join(row.hex() for row in rows).encode()
    path.write_bytes(payload)
    return rows, sha(payload)
