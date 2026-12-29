"""The store (two banks of 1,024 16-bit words), its streaming engine and its host interface.

`MimicStore` is the reference model with the store around it. It is a
wrapper and changes nothing in `model.py`: every clock it gives the model
one bus access, the host's if there is one, otherwise the engine's. So what
the store does to a machine is, access for access, what a host could have
done over SPI:

    a page swap     32 writes of IMEM_DATA with the machine held, then
                    `jmp 0` through SM_INSTR
    a stream out    writes of a machine's TXF while it has room
    a stream in     reads of a machine's RXF while it holds a word

The store registers are

    STORE_BANK  0x66  [0] host, [1] TX, [2] RX and look-up, [3] pages
                     Bank zero after reset. Select a stream or page bank when
                     idle. Allow one clock to refill after a host bank change.
    STORE_PTR   0x1B  [9:0] word address of the next host access
    STORE_DATA  0x1C  write: the word goes there; read: the word there;
                      the address then goes up by one
    PAGE_ORDER  0x6B  bit 0: round-robin page grants. Zero selects lowest first.
    PAGE_LOAD   0x1D  write: [4:0] page, [9:8] machine: swap that machine
                      to that page. read: [3:0] machines waiting for a
                      swap or in one
    STREAM_TX   0x1E  [9:0] next address, [25:16] end (the first address not
                      sent), [27] wide, [29:28] machine, [31] running
    STREAM_RX   0x1F  into the store, with the same address, machine and
                      running fields. Bit 27 selects byte lookups.

In wide TX mode two consecutive 16-bit store words make one 32-bit
FIFO entry, low half first. Start and end still count store words.
A pair can wrap inside the selected bank. Start and end must have
the same parity or the stream stays stopped. With RUN set, equal
addresses send the entire selected bank (512 pairs). RUN stays set until
the last pair reaches the FIFO.

In ordinary TX mode a single word fills both halves of a FIFO entry.
Equal addresses send nothing. RUN clears on the final fetch, so a
last entry can still be waiting to reach the FIFO.

Looking up: bit 30 of STREAM_RX, LOOK. With it the words the machine pushes are not kept one after another:
each is an address, and the store answers with the word it has there, into
the same machine's TX FIFO. A program then reads the store wherever it
likes: `push`, then `pull`, which waits the three clocks the answer takes.
Bit 27, BYTES: the address counts bytes (eleven bits; the low bit picks
the half of the word) and the answer is that byte. For the host it is
still what it could have done itself: read RXF, look in the store, write
TXF.

A write of the host's that the sequencer refuses is made again. The
engine's page words go through the same write sequencer as the host's
writes to the configuration registers and the program memories, and the
sequencer refuses a write in the two clocks after it has taken one. So a
write of the host's can arrive while the sequencer is busy with a page
word. It then waits, the engine gets no access, and in the first clock
the sequencer is free the store makes the write again, with what is on
the host's address and data lines (the SPI port holds them). That is two
clocks later at the most. A new access by the host in a waiting clock
takes the waiting write's place. Only a page word makes a write wait: a
write of the host's that follows another of its own within two clocks,
which the SPI port cannot produce, is refused as it always was, so a
chip whose store is left alone is still the chip without one, clock for
clock.

Writing at an address: bit 26 of STREAM_RX, WRITES, beside LOOK and
without BYTES. A pushed word with its own bit 26 set is then no question.
Its bits 25..16 are an address and its bits 15..0 are written to the
store there; nothing comes back. A word with bit 26 clear is looked up
as before. So one machine can be a memory that is read and written.

A program asks for a page itself by writing pins 27 to 31 with SET or
side-set, mapped with pin 27 as the base, if bit 29 of its machine's
EXTCTRL (PAGES) is set.

Timing, in clocks, is part of the specification; `sw/tests/test_store.py`
pins it.
"""
import types

from . import isa
from . import regs as R
from .model import Mimic

STORE_PTR, STORE_DATA, PAGE_LOAD, STREAM_TX, STREAM_RX = R.STORE_PTR, R.STORE_DATA, R.PAGE_LOAD, R.STREAM_TX, R.STREAM_RX
WORDS = 1024
PAGE_WORDS = 32
EXTCTRL_PAGES_LSB = R.EXTCTRL_PAGES_LSB
VPIN_PAGE_LSB, VPIN_PAGE_COUNT = 27, 5
JMP_0 = 0x0000
HOSTRX_TOP = getattr(R, "EXTCTRL_HOSTRX_TOP_LSB", 10)


HOST_BANK, TX_BANK, RX_BANK, PAGE_BANK = range(4)


def _mask(n):
    return (1 << n) - 1


STREAM_LOOK_LSB, STREAM_BYTES_LSB = R.STREAM_LOOK_LSB, R.STREAM_BYTES_LSB
STREAM_WRITES_LSB, LOOK_WRITE_LSB = R.STREAM_WRITES_LSB, R.LOOK_WRITE_LSB


class _Stream:
    def __init__(self, can_look=False, can_write=False, can_widen=False):
        self.addr = self.end = self.sm = 0
        self.run = False
        self.word = 0
        self.have = False
        self.can_widen = can_widen
        self.wide = False
        self.low = 0
        self.can_look = can_look        # (the incoming stream only)
        self.can_write = can_write
        self.look = self.bytes = False
        self.writes = False             # WRITES: a pushed word with bit 26 set is a write at an address
        self.wr = False                 # the word in hand is such a write, to `addr`
        self.ans = 0                    # the answer to a look-up, on its way to the TX FIFO
        self.ans_have = False

    def value(self):
        return self.addr | (self.end << 16) | (self.sm << 28) | (int(self.run) << 31) \
            | (int(self.look) << STREAM_LOOK_LSB) | (int(self.bytes) << STREAM_BYTES_LSB) \
            | (int(self.writes) << STREAM_WRITES_LSB) | (int(self.wide) << R.STREAM_WIDE_LSB)

    def load(self, data):
        self.addr, self.end = data & (WORDS - 1), (data >> 16) & (WORDS - 1)
        self.sm = (data >> 28) & 3
        self.wide = self.can_widen and bool(data >> R.STREAM_WIDE_LSB & 1)
        self.look = self.can_look and bool(data >> STREAM_LOOK_LSB & 1)
        self.bytes = self.look and bool(data >> STREAM_BYTES_LSB & 1)
        self.writes = self.can_write and self.look and not self.bytes and bool(data >> STREAM_WRITES_LSB & 1)
        self.wr = False
        # RUN with equal addresses means all 512 pairs in wide mode.
        # A look-up keeps running until the host stops it.
        self.run = bool(data >> 31 & 1) and (self.look or self.wide or self.addr != self.end)
        if self.wide and (self.end - self.addr) % 2:
            self.run = False
        self.have = self.ans_have = False

    def advance(self):
        self.addr = (self.addr + 1) % WORDS
        if self.addr == self.end:
            self.run = False


class MimicStore:
    """The model (`self.core`, an unchanged `Mimic`) and the store."""

    def __init__(self, lookup=True, waits=True, writes=True, **model_args):
        self.lookup = lookup            # False: the chip as it was before the look-up (for the control in the tests)
        self.waits = waits              # False: the chip as it was when a refused host write was lost
        self.writes = writes and lookup # False: the chip as it was before a program could write at an address
        self.core = Mimic(**model_args)
        self.reset()

    def __getattr__(self, name):            # everything else is the chip's
        return getattr(self.core, name)

    def reset(self):
        self.core.reset()
        n = self.core.n_sm
        if "mem" not in self.__dict__:      # a reset does not clear the macro: what is in it stays
            self.mem = [0] * WORDS
            self.upper = [0] * WORDS
        self.bank = 0
        self.ptr = 0
        self.ahead = 0                  # the word at `ptr`, read ahead for the host
        self.refill = False             # ... is to be read again
        self.pages_en = [False] * n     # EXTCTRL.PAGES, per machine
        self._ext_pending = None        # an EXTCTRL write on its way through the sequencer
        self.page_pins = [0] * n        # what each machine last wrote to pins 27..31
        self.pend = [False] * n         # a swap asked for ...
        self.pend_page = [0] * n        # ... to this page
        self.hold = 0                   # machines held for a swap, one bit each
        self.fair_pages = False
        self.pg_busy = False
        self.pg_sm = self.pg_page = self.pg_word = 0
        self.pg_have = False
        self.pg_data = 0
        self.pg_jump = 0                # 1: the jump has been written and runs in the next clock
        self.tx = _Stream(can_widen=True)
        self.rx = _Stream(can_look=self.lookup, can_write=self.writes)
        self.wait = None                # (address, data) of a host write the sequencer refused, waiting to be made again
        self.ew = 0                     # clocks for which the sequencer is still busy with a page word of the engine's
        self.swaps = 0                  # swaps completed (for tests and the page)
        self.did = []                   # what the store did in the last clock (for coverage)

    def _memory(self, selector):
        return self.upper if self.bank & (1 << selector) else self.mem

    # ------------------------------------------------------------ one clock
    def _plan(self, bus):
        """What this clock will do, worked out from the state at its start
        and changing nothing: the host's access to the store's own
        registers, who gets the macro's port, and who gets the bus."""
        core, n = self.core, self.core.n_sm
        bank_access = bus is not None and bus[1] == R.STORE_BANK
        own = bank_access or (bus is not None and STORE_PTR <= bus[1] <= STREAM_RX)
        rdata = None
        port_free = True                # the macro does one thing a clock
        nxt = {}                        # the store's own registers at the next edge

        # 1. the host at the store's own registers
        if own:
            kind, addr = bus[0], bus[1]
            data = bus[2] & 0xFFFFFFFF if kind == "w" else 0
            if bank_access:
                rdata = self.bank
                if kind == "w" and data < 16:
                    # A busy engine keeps its bank even during a host change.
                    busy = (int(self.tx.run or self.tx.have) << 1
                            | int(self.rx.run) << 2 | int(bool(self.hold)) << 3)
                    nxt["bank"] = (self.bank & busy) | (data & ~busy)
                    if (data ^ self.bank) & 1:
                        nxt["refill"] = True
            elif addr == STORE_PTR:
                rdata = self.ptr
                if kind == "w":
                    nxt["ptr"], nxt["refill"] = data & (WORDS - 1), True
            elif addr == STORE_DATA:
                rdata = self.ahead
                if kind == "w":
                    nxt["mem"] = (self.ptr, data & 0xFFFF)
                    port_free = False
                nxt["ptr"], nxt["refill"] = (self.ptr + 1) % WORDS, True
            elif addr == PAGE_LOAD:
                rdata = sum(1 << i for i in range(n) if self.pend[i]) | (self.hold & _mask(n))
                if kind == "w":
                    nxt["ask"] = ((data >> 8) & 3, data & 31)
            else:
                s = self.tx if addr == STREAM_TX else self.rx
                rdata = s.value()
                if kind == "w":
                    nxt["stream"] = (s, data)
        host_bus = None if own else bus

        # 1a. a write of the host's that the sequencer refused: made again
        # in the first clock the sequencer is free, unless the host has a
        # new access; the engine gets no access while it waits
        waiting = self.wait is not None and bus is None
        if waiting and core.sw_stage == 0:
            host_bus = ("w",) + self.wait
            nxt["made again"] = True
        if (self.waits and bus is not None and not own and bus[0] == "w" and R.is_sequenced(bus[1], n)
                and self.ew):
            nxt["wait"] = (bus[1], bus[2] & 0xFFFFFFFF)
        elif waiting and core.sw_stage != 0:
            nxt["wait"] = self.wait

        # 2. the macro's port: the host's read-ahead, then the engine's fetches
        if port_free and self.refill:
            nxt["ahead"], port_free = self._memory(HOST_BANK)[self.ptr], False
            nxt.setdefault("refill", False)
        fetch = None
        if port_free and self.pg_busy and not self.pg_have and self.pg_word < PAGE_WORDS:
            fetch, port_free = ("page", self.pg_page * PAGE_WORDS + self.pg_word), False
        if port_free and self.rx.have and (not self.rx.look or self.rx.wr):
            fetch, port_free = ("rx_store", self.rx.addr), False
        if port_free and self.rx.have and self.rx.look and not self.rx.wr and not self.rx.ans_have:
            where = self.rx.word & (2 * WORDS - 1) if self.rx.bytes else (self.rx.word & (WORDS - 1)) << 1
            fetch, port_free = ("look", where), False       # (a byte address: the low bit picks the half)
        if port_free and self.tx.run and not self.tx.have and (self.tx.wide or self.tx.addr != self.tx.end):
            fetch, port_free = ("tx", self.tx.addr), False

        # 3. the bus: the host's access, or one of the engine's
        engine = None
        core_bus = host_bus
        # Keep the former bus priority at this address, including on a read.
        if host_bus is None and not waiting and not bank_access:
            if self.pg_busy and self.pg_have and core.sw_stage == 0:
                engine = "page_word"
                core_bus = ("w", R.IMEM_DATA, self.pg_data)
            elif self.pg_busy and self.pg_word == PAGE_WORDS and self.pg_jump == 0 and core.sw_stage == 0:
                engine = "page_jump"
                core_bus = ("w", R.sm_reg(self.pg_sm, R.SM_INSTR), JMP_0)
            elif self.tx.have and not core.fifo[self.tx.sm].tx_full:
                engine = "tx"
                low = self.tx.low if self.tx.wide else self.tx.word
                core_bus = ("w", R.sm_reg(self.tx.sm, R.SM_TXF), low | (self.tx.word << 16))
            elif self.rx.ans_have and not core.fifo[self.rx.sm].tx_full:
                engine = "look_tx"
                core_bus = ("w", R.sm_reg(self.rx.sm, R.SM_TXF), self.rx.ans)
            elif self._rx_can_take(fetch) and not core.fifo[self.rx.sm].rx_empty:
                engine = "rx"
                core_bus = ("r", R.sm_reg(self.rx.sm, R.SM_RXF))
        return own, rdata, nxt, host_bus, fetch, engine, core_bus

    def own_read(self, addr):
        """What one of the store's own registers shows (it is chosen by the
        address lines alone, access or not)."""
        n = self.core.n_sm
        if addr == R.STORE_BANK:
            return self.bank
        if addr == STORE_PTR:
            return self.ptr
        if addr == STORE_DATA:
            return self.ahead
        if addr == PAGE_LOAD:
            return sum(1 << i for i in range(n) if self.pend[i]) | (self.hold & _mask(n))
        return (self.tx if addr == STREAM_TX else self.rx).value()

    def expect_read(self, addr, pins, bus=None):
        """What the read data of the host's bus shows in this clock, with
        `addr` on its address lines, whoever has the bus. (The SPI port looks
        at it a clock before it says "read"; the lockstep test looks in every
        clock.)"""
        if STORE_PTR <= addr <= STREAM_RX or addr == R.STORE_BANK:
            return self.own_read(addr)
        if addr == R.PAGE_ORDER:
            return int(self.fair_pages)
        return self.core._bus_read(addr, {}, pins)

    def snapshot(self):
        """The core's state and the store's (the macro's contents apart)."""
        d = self.core.snapshot()
        d["store"] = {"ptr": self.ptr, "refill": int(self.refill), "ahead": self.ahead,
                      "pages_en": sum(int(b) << i for i, b in enumerate(self.pages_en)),
                      "page_pins": tuple(self.page_pins), "pend": sum(int(b) << i for i, b in enumerate(self.pend)),
                      "pend_page": tuple(self.pend_page), "hold": self.hold,
                      "pg": (int(self.pg_busy), self.pg_sm, self.pg_page, self.pg_word, int(self.pg_have),
                             self.pg_data, self.pg_jump),
                      "wait": (int(self.wait is not None), self.ew),
                      "tx": (self.tx.addr, self.tx.end, self.tx.sm, int(self.tx.run), int(self.tx.have), self.tx.word),
                      "wide": (int(self.tx.wide), self.tx.low),
                      "rx": (self.rx.addr, self.rx.end, self.rx.sm, int(self.rx.run), int(self.rx.have), self.rx.word),
                      "look": (int(self.rx.look), int(self.rx.bytes), int(self.rx.ans_have),
                               self.rx.ans if self.rx.ans_have else 0),
                      "writes": (int(self.rx.writes), int(self.rx.wr))}
        return d

    def step(self, pads_in=0, bus=None, mid=None):
        core, n = self.core, self.core.n_sm
        own, rdata, nxt, host_bus, fetch, engine, core_bus = self._plan(bus)
        if not (own and bus[0] == "r"):
            rdata = None
        swap_ptr = None
        if engine == "page_word":
            swap_ptr = (core.imem_ptr, core.imem_mask)              # the engine has a pointer of its own
            core.imem_ptr, core.imem_mask = self.pg_word, 1 << self.pg_sm

        # a write of EXTCTRL carries the PAGES bit, which the model does not know
        ext = None
        if core_bus is not None and core_bus[0] == "w" and core_bus[1] >= R.SM_BASE and core.sw_stage == 0:
            i, off = divmod(core_bus[1] - R.SM_BASE, R.SM_STRIDE)
            if i < n and off == R.SM_EXTCTRL:
                ext = (i, bool(core_bus[2] >> EXTCTRL_PAGES_LSB & 1))

        # what the Verilog has in its registers at the start of the clock, and
        # works with during it: where each machine's SET and side-set go, and
        # which half of a pushed word the store takes. A write of the host's
        # that changes one of them in this very clock counts from the next.
        # (Only for a machine that may ask for a page, and only in a clock in
        # which the store takes a word: this runs on every clock of every test.)
        maps = None
        if any(self.pages_en):
            maps = [types.SimpleNamespace(set_base=m.set_base, set_count=m.set_count, sideset_count=m.sideset_count,
                                          sideset_base=m.sideset_base, side_pindir=m.side_pindir, side_en=m.side_en)
                    if self.pages_en[i] else None for i, m in enumerate(core.sm)]
        rx_top = engine == "rx" and bool(core.sm[self.rx.sm].extctrl >> HOSTRX_TOP & 1)

        # the held machines stand still, exactly as if their enable bits were 0
        enable = core.sm_enable
        core.sm_enable = enable & ~self.hold
        r = core.step(pads_in, core_bus, mid)
        if core_bus is not None and core_bus[0] == "w" and core_bus[1] == R.CTRL:
            enable = core.sm_enable | 0                             # the host has just written the enables
            enable = core_bus[2] & _mask(n)
        core.sm_enable = enable
        if swap_ptr is not None:
            core.imem_ptr, core.imem_mask = swap_ptr
        if host_bus is not None and host_bus[0] == "r":
            rdata = int(self.fair_pages) if host_bus[1] == R.PAGE_ORDER else r
            if host_bus[1] == R.CTRL:                               # the host sees the enables it wrote
                rdata = (r & ~_mask(n)) | enable

        # 4. what the machines wrote to the page pins this clock
        asks = []
        for i, e in enumerate(core.last):
            if self.pages_en[i] and not (self.hold >> i) & 1:
                page = self._page_write(maps[i], e, self.page_pins[i])
                if page is not None:
                    self.page_pins[i] = page
                    asks.append((i, page))
        if "ask" in nxt:
            asks.append(nxt["ask"])                                 # the host's request wins over the program's
        self.did = ["page asked by a program"] * len(asks)
        if "ask" in nxt:
            self.did[-1] = "page asked by the host"
        if engine:
            self.did.append("engine: " + engine)
        if fetch:
            self.did.append("macro: write at an address" if fetch[0] == "rx_store" and self.rx.wr else "macro: " + fetch[0])
        if "mem" in nxt:
            self.did.append("macro: host write")
        if "ahead" in nxt:
            self.did.append("macro: read ahead")
        if engine and bus is not None:
            self.did.append("engine and host in one clock")
        if "wait" in nxt:
            self.did.append("host write waits" if self.wait is None or bus is not None else "host write still waits")
        if "made again" in nxt:
            self.did.append("host write made again")
        self.wait = nxt.get("wait")
        self.ew = 2 if engine == "page_word" else max(0, self.ew - 1)
        for i, page in asks:
            self.pend[i], self.pend_page[i] = True, page
            self.hold |= 1 << i

        # 5. the engine's own state at the edge
        if engine == "page_word":
            self.pg_have, self.pg_word = False, self.pg_word + 1
        elif engine == "page_jump":
            self.pg_jump = 1
        elif engine == "tx":
            self.tx.have = False
            if self.tx.wide:
                self.tx.advance()                 # high half acknowledged by the FIFO
        elif engine == "look_tx":
            self.rx.ans_have = False
        first = 0
        if self.pg_busy and self.pg_jump == 1 and engine != "page_jump":
            if self.fair_pages:
                first = (self.pg_sm + 1) % n
            if not self.pend[self.pg_sm]:                           # (asked for again meanwhile: it stays held)
                self.hold &= ~(1 << self.pg_sm)                     # the forced jump ran in this clock
            self.pg_busy, self.pg_jump = False, 0
            self.swaps += 1
            self.did.append("swap done")
        if not self.pg_busy:
            for offset in range(n):
                i = (first + offset) % n
                if self.pend[i]:
                    self.pend[i] = False
                    self.hold |= 1 << i                             # (asked for in the very clock its last swap ended)
                    self.pg_busy, self.pg_sm, self.pg_page = True, i, self.pend_page[i]
                    self.pg_word, self.pg_have, self.pg_jump = 0, False, 0
                    break
        stale = False
        if fetch is not None:
            what, addr = fetch
            if what == "page":
                self.pg_data, self.pg_have = self._memory(PAGE_BANK)[addr], True
            elif what == "look":
                word = self._memory(RX_BANK)[addr >> 1]
                if self.rx.bytes:
                    self.rx.ans = (word >> 8 if addr & 1 else word) & 0xFF
                else:
                    self.rx.ans = word | (word << 16)       # as a stream out gives it
                self.rx.ans_have, self.rx.have = True, False
            elif what == "tx":
                if self.tx.wide and (self.tx.end - addr) % 2:
                    self.tx.low, self.tx.have = self.tx.word, True
                else:
                    self.tx.have = not self.tx.wide
                    self.tx.advance()
                self.tx.word = self._memory(TX_BANK)[addr]
            elif self.rx.wr:                                # a write at an address: no next address, no end
                self._memory(RX_BANK)[addr] = self.rx.word
                self.rx.have = self.rx.wr = False
                stale = addr == self.ptr and (self.bank ^ (self.bank >> 2)) & 1 == 0
            else:
                self._memory(RX_BANK)[addr] = self.rx.word
                self.rx.have = False
                stale = addr == self.ptr and (self.bank ^ (self.bank >> 2)) & 1 == 0
                self.rx.addr = (self.rx.addr + 1) % WORDS
                if self.rx.addr == self.rx.end:
                    self.rx.run = False
        if engine == "rx":                                          # after the word before it has gone to the macro
            self.rx.word, self.rx.have = ((r >> 16) if rx_top else r) & 0xFFFF, True
            if self.rx.writes and r >> LOOK_WRITE_LSB & 1:
                self.rx.wr, self.rx.word, self.rx.addr = True, r & 0xFFFF, (r >> 16) & (WORDS - 1)
        if self._ext_pending is not None:
            i, on = self._ext_pending
            self.pages_en[i] = on
            self._ext_pending = None
        if ext is not None:
            self._ext_pending = ext

        # 6. the host's writes to the store's registers
        if bus is not None and bus[0] == "w" and bus[1] == R.PAGE_ORDER:
            self.fair_pages = bool(bus[2] & 1)
        if "mem" in nxt:
            self._memory(HOST_BANK)[nxt["mem"][0]] = nxt["mem"][1]
        if "bank" in nxt:
            self.bank = nxt["bank"]
        if "ahead" in nxt:
            self.ahead = nxt["ahead"]
        if "ptr" in nxt:
            self.ptr = nxt["ptr"]
        if "refill" in nxt:
            self.refill = nxt["refill"]
        if stale:                       # a machine wrote the word the host's pointer is at: it is read ahead again
            self.refill = True
        if "stream" in nxt:
            nxt["stream"][0].load(nxt["stream"][1])
        return rdata

    def _rx_can_take(self, fetch):
        """May the incoming stream take a word from the machine this clock?
        Yes while it has room, counting the word that is on its way to the
        macro: that one must be going there in this very clock, so that a
        word a clock is kept up while nothing else wants the macro."""
        rx = self.rx
        if not rx.run:
            return False
        if rx.look:
            return not rx.have          # one question at a time
        left = (rx.end - rx.addr) % WORDS
        if not rx.have:
            return left >= 1
        return fetch is not None and fetch[0] == "rx_store" and left >= 2

    @staticmethod
    def _page_write(sm, e, was):
        """The page a machine names with this clock's instruction, or None.
        Pins 27 to 31 are reached like the CRC unit's pins: by SET PINS and by
        side-set, and only when the base is pin 27."""
        if not e.evaluated:
            return None
        instr = e.instr
        op, ds, hi, idx = instr >> 13, (instr >> 8) & 31, (instr >> 5) & 7, instr & 31
        mask = val = 0

        def pins(data, base, count):
            if base != VPIN_PAGE_LSB:           # the base has to be pin 27 itself
                return 0, 0
            return _mask(count) & 31, data & _mask(count) & 31

        if op == isa.OP_SET and hi == isa.SET_PINS and not e.stalled:
            mask, val = pins(idx, sm.set_base, sm.set_count)
        count = sm.sideset_count
        if count and not sm.side_pindir:
            field = ds >> (5 - count)
            bits = count - 1 if sm.side_en else count
            if (not sm.side_en) or (ds & 0x10):
                m, v = pins(field, sm.sideset_base, bits)
                val, mask = (val & ~m) | v, mask | m
        if not mask:
            return None
        return (was & ~mask) | (val & mask)


# ---------------------------------------------------------------- for scripts
from .host import Host, ModelBus, _check      # noqa: E402


class StoreBus(ModelBus):
    """The model's bus with the one thing a host has to know about the store:
    a word is read ahead in the clock after an access to STORE_PTR or
    STORE_DATA, so two such accesses are at least two clocks apart. Over SPI
    they are sixteen apart and nothing needs doing; here a clock is added."""

    # Match SpiBus: direct register writes by drivers count too. Once
    # pages have been enabled, a running program can request another.
    _stream_tx = _stream_rx = _pages_used = False

    def write(self, addr, data):
        if addr == R.STREAM_TX:
            self._stream_tx = bool(data & (1 << 31))
        elif addr == R.STREAM_RX:
            self._stream_rx = bool(data & (1 << 31))
        elif addr == R.PAGE_LOAD:
            self._pages_used = True
        elif addr >= R.SM_BASE and (addr - R.SM_BASE) % R.SM_STRIDE == R.SM_EXTCTRL:
            self._pages_used |= bool(data & (1 << R.EXTCTRL_PAGES_LSB))
        if R.is_sequenced(addr):
            self._step(("w", addr, data & 0xFFFFFFFF))
            while getattr(self.model, "wait", None) is not None:
                self._step(None)        # the sequencer was busy with a page word: the write waits, a clock or two
            self._step(None)
            self._step(None)
            return
        super().write(addr, data)
        if addr in (STORE_PTR, STORE_DATA, R.STORE_BANK):
            self.idle(1)

    def read(self, addr):
        value = super().read(addr)
        if addr == STORE_DATA:
            self.idle(1)
        return value


class StoreHost(Host):
    """`Host` with the store's registers."""
    _banks = False       # used since the last clear

    def store_banks(self, *, host=0, tx=0, rx=0, pages=0):
        """Set all four selectors. Read back the accepted mask. A busy
        engine keeps its old bank and the host can still switch."""
        for bit in (host, tx, rx, pages):
            if not isinstance(bit, (int, bool)) or bit not in (0, 1):
                raise ValueError("a store bank must be 0 or 1")
        self.bus.write(R.STORE_BANK, host | tx << 1 | rx << 2 | pages << 3)
        accepted = self.bus.read(R.STORE_BANK)
        self._banks = bool(accepted)
        return accepted

    def store_write(self, addr, words, wide=False):
        """At 16-bit address `addr`, store 16-bit words or 32-bit pairs, low half first."""
        _check(addr, WORDS - 1, "store address")
        _check(wide, 1, "wide")
        words = list(words)
        for w in words:
            _check(w, 0xffffffff if wide else 0xffff, "store word")
        self.bus.write(STORE_PTR, addr)
        for w in words:
            self.bus.write(STORE_DATA, w & 0xFFFF if wide else w)
            if wide:
                self.bus.write(STORE_DATA, (w >> 16) & 0xFFFF)

    def store_read(self, addr, count, wide=False):
        """Read 16-bit words or 32-bit pairs in store_write order."""
        _check(addr, WORDS - 1, "store address")
        _check(wide, 1, "wide")
        if not isinstance(count, int) or count < 0:
            raise ValueError("store read count must be a nonnegative integer")
        self.bus.write(STORE_PTR, addr)
        if wide:
            return [self.bus.read(STORE_DATA) | (self.bus.read(STORE_DATA) << 16) for _ in range(count)]
        return [self.bus.read(STORE_DATA) for _ in range(count)]

    def store_page(self, page, prog):
        """Put a program into a page (the rest of the page is `jmp 0`)."""
        _check(page, WORDS // PAGE_WORDS - 1, "page")
        words = list(prog.instructions)
        _check(len(words), PAGE_WORDS, "page instruction count")
        self.store_write(page * PAGE_WORDS, words + [JMP_0] * (PAGE_WORDS - len(words)))

    _fair_pages = False

    def page_fair(self, enabled=True):
        """Rotate priority after each page load until the queue empties."""
        _check(enabled, 1, "page fairness")
        self.bus.write(R.PAGE_ORDER, int(enabled))
        self._fair_pages = bool(enabled)

    def clear(self):
        super().clear()
        if self._banks:
            self.store_banks()
        if self._fair_pages:
            self.page_fair(False)

    def page_load(self, sm, page):
        _check(sm, self.n_sm - 1, "page machine")
        _check(page, WORDS // PAGE_WORDS - 1, "page")
        self.bus.write(PAGE_LOAD, (sm << 8) | page)

    def page_busy(self):
        return self.bus.read(PAGE_LOAD)

    def stream_tx(self, sm, addr, count, wide=False):
        """Send `count` FIFO entries from 16-bit address `addr`. With wide=True
        each takes two addresses, as in store_write(..., wide=True).
        Count 512 uses the whole selected bank. A zero count stops the stream."""
        _check(sm, self.n_sm - 1, "TX machine")
        _check(addr, WORDS - 1, "TX address")
        _check(wide, 1, "wide")
        _check(count, WORDS // 2 if wide else WORDS - 1, "TX stream count")
        run = 1 << 31
        if wide:
            if not count:
                run = 0
            count *= 2
        self.bus.write(STREAM_TX, addr | (((addr + count) % WORDS) << 16) | (sm << 28)
                       | (int(wide) << R.STREAM_WIDE_LSB) | run)

    def stream_rx(self, sm, addr, count):
        _check(sm, self.n_sm - 1, "RX machine")
        _check(addr, WORDS - 1, "RX address")
        _check(count, WORDS - 1, "RX stream count")
        self.bus.write(STREAM_RX, addr | (((addr + count) % WORDS) << 16) | (sm << 28) | (1 << 31))

    def look_up(self, sm, bytes=False, writes=False):
        """The store answers machine `sm`: each word it pushes is an address
        and the word there (the byte, with `bytes`) comes back in its TX
        queue. With `writes`, a pushed word with bit 26 set is written to
        the store at the address in its bits 25..16 instead."""
        _check(sm, self.n_sm - 1, "lookup machine")
        _check(bytes, 1, "bytes")
        _check(writes, 1, "writes")
        if bytes and writes:
            raise ValueError("lookup writes require whole words (bytes=False)")
        self.bus.write(STREAM_RX, (1 << 31) | (1 << STREAM_LOOK_LSB) | (int(bytes) << STREAM_BYTES_LSB)
                       | (int(writes) << STREAM_WRITES_LSB) | (sm << 28))

    def stream_left(self, rx=False):
        """Words the stream has still to move, and whether it is running."""
        v = self.bus.read(STREAM_RX if rx else STREAM_TX)
        left = ((v >> 16) - v) % WORDS
        if not rx and v & (1 << R.STREAM_WIDE_LSB):
            left = ((left or WORDS) + 1) // 2 if v >> 31 else 0
        return left, bool(v >> 31)
