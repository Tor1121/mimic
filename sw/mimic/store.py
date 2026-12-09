"""The store: a memory macro beside the chip, as planned in
docs/store-study.md. A STUDY: nothing of this is in the chip.

`MimicStore` is the reference model with the store around it. It is a
wrapper and changes nothing in `model.py`: every clock it gives the model
one bus access, the host's if there is one, otherwise the engine's. So what
the store does to a machine is, access for access, what a host could have
done over SPI:

    a page swap     32 writes of IMEM_DATA with the machine held, then
                    `jmp 0` through SM_INSTR
    a stream out    writes of a machine's TXF while it has room
    a stream in     reads of a machine's RXF while it holds a word

The registers (the five addresses the chip has free):

    STORE_PTR   0x1B  [9:0] word address of the next host access
    STORE_DATA  0x1C  write: the word goes there; read: the word there;
                      the address then goes up by one
    PAGE_LOAD   0x1D  write: [4:0] page, [9:8] machine: swap that machine
                      to that page. read: [3:0] machines waiting for a
                      swap or in one
    STREAM_TX   0x1E  [9:0] next address, [25:16] end (the first address not
                      sent), [29:28] machine, [31] running
    STREAM_RX   0x1F  the same, into the store

A program asks for a page itself by writing pins 27 to 31 with SET or
side-set, if bit 29 of its machine's EXTCTRL (PAGES) is set.

Timing, in clocks, is part of the specification; `sw/tests/test_store.py`
pins it.
"""
from . import isa
from . import regs as R
from .model import Mimic

STORE_PTR, STORE_DATA, PAGE_LOAD, STREAM_TX, STREAM_RX = 0x1B, 0x1C, 0x1D, 0x1E, 0x1F
WORDS = 1024
PAGE_WORDS = 32
EXTCTRL_PAGES_LSB = 29
VPIN_PAGE_LSB, VPIN_PAGE_COUNT = 27, 5
JMP_0 = 0x0000
HOSTRX_TOP = getattr(R, "EXTCTRL_HOSTRX_TOP_LSB", 10)


def _mask(n):
    return (1 << n) - 1


class _Stream:
    def __init__(self):
        self.addr = self.end = self.sm = 0
        self.run = False
        self.word = 0
        self.have = False

    def value(self):
        return self.addr | (self.end << 16) | (self.sm << 28) | (int(self.run) << 31)

    def load(self, data):
        self.addr, self.end = data & (WORDS - 1), (data >> 16) & (WORDS - 1)
        self.sm, self.run = (data >> 28) & 3, bool(data >> 31 & 1)
        self.have = False


class MimicStore:
    """The model (`self.core`, an unchanged `Mimic`) and the store."""

    def __init__(self, **model_args):
        self.core = Mimic(**model_args)
        self.reset()

    def __getattr__(self, name):            # everything else is the chip's
        return getattr(self.core, name)

    def reset(self):
        self.core.reset()
        n = self.core.n_sm
        self.mem = [0] * WORDS
        self.ptr = 0
        self.ahead = 0                  # the word at `ptr`, read ahead for the host
        self.refill = False             # ... is to be read again
        self.pages_en = [False] * n     # EXTCTRL.PAGES, per machine
        self._ext_pending = None        # an EXTCTRL write on its way through the sequencer
        self.page_pins = [0] * n        # what each machine last wrote to pins 27..31
        self.pend = [False] * n         # a swap asked for ...
        self.pend_page = [0] * n        # ... to this page
        self.hold = 0                   # machines held for a swap, one bit each
        self.pg_busy = False
        self.pg_sm = self.pg_page = self.pg_word = 0
        self.pg_have = False
        self.pg_data = 0
        self.pg_jump = 0                # 0: words still to write; 1: jump written; 2: jump done
        self.tx, self.rx = _Stream(), _Stream()
        self.swaps = 0                  # swaps completed (for tests and the page)

    # ------------------------------------------------------------ one clock
    def step(self, pads_in=0, bus=None, mid=None):
        core, n = self.core, self.core.n_sm
        own = bus is not None and STORE_PTR <= bus[1] <= STREAM_RX
        rdata = None
        port_free = True                # the macro does one thing a clock
        nxt = {}                        # the store's own registers at the next edge

        # 1. the host at the store's own registers
        if own:
            kind, addr = bus[0], bus[1]
            data = bus[2] & 0xFFFFFFFF if kind == "w" else 0
            if addr == STORE_PTR:
                if kind == "w":
                    nxt["ptr"], nxt["refill"] = data & (WORDS - 1), True
                else:
                    rdata = self.ptr
            elif addr == STORE_DATA:
                if kind == "w":
                    nxt["mem"] = (self.ptr, data & 0xFFFF)
                    port_free = False
                else:
                    rdata = self.ahead
                nxt["ptr"], nxt["refill"] = (self.ptr + 1) % WORDS, True
            elif addr == PAGE_LOAD:
                if kind == "w":
                    nxt["ask"] = ((data >> 8) & 3, data & 31)
                else:
                    rdata = sum(1 << i for i in range(n) if self.pend[i]) | (self.hold & _mask(n))
            else:
                s = self.tx if addr == STREAM_TX else self.rx
                if kind == "w":
                    nxt["stream"] = (s, data)
                else:
                    rdata = s.value()
        host_bus = None if own else bus

        # 2. the macro's port: the host's read-ahead, then the engine's fetches
        if port_free and self.refill:
            nxt["ahead"], port_free = self.mem[self.ptr], False
            nxt.setdefault("refill", False)
        fetch = None
        if port_free and self.pg_busy and not self.pg_have and self.pg_word < PAGE_WORDS:
            fetch, port_free = ("page", self.pg_page * PAGE_WORDS + self.pg_word), False
        if port_free and self.rx.have:
            fetch, port_free = ("rx_store", self.rx.addr), False
        if port_free and self.tx.run and not self.tx.have and self.tx.addr != self.tx.end:
            fetch, port_free = ("tx", self.tx.addr), False

        # 3. the bus: the host's access, or one of the engine's
        engine = None
        core_bus = host_bus
        swap_ptr = None
        if host_bus is None:
            if self.pg_busy and self.pg_have and core.sw_stage == 0:
                engine = "page_word"
                core_bus = ("w", R.IMEM_DATA, self.pg_data)
                swap_ptr = (core.imem_ptr, core.imem_mask)          # the engine has a pointer of its own
                core.imem_ptr, core.imem_mask = self.pg_word, 1 << self.pg_sm
            elif self.pg_busy and self.pg_word == PAGE_WORDS and self.pg_jump == 0 and core.sw_stage == 0:
                engine = "page_jump"
                core_bus = ("w", R.sm_reg(self.pg_sm, R.SM_INSTR), JMP_0)
            elif self.tx.have and not core.fifo[self.tx.sm].tx_full:
                engine = "tx"
                core_bus = ("w", R.sm_reg(self.tx.sm, R.SM_TXF), self.tx.word | (self.tx.word << 16))
            elif (self.rx.run and not self.rx.have and self.rx.addr != self.rx.end
                  and not core.fifo[self.rx.sm].rx_empty):
                engine = "rx"
                core_bus = ("r", R.sm_reg(self.rx.sm, R.SM_RXF))

        # a write of EXTCTRL carries the PAGES bit, which the model does not know
        ext = None
        if core_bus is not None and core_bus[0] == "w" and core_bus[1] >= R.SM_BASE and core.sw_stage == 0:
            i, off = divmod(core_bus[1] - R.SM_BASE, R.SM_STRIDE)
            if i < n and off == R.SM_EXTCTRL:
                ext = (i, bool(core_bus[2] >> EXTCTRL_PAGES_LSB & 1))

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
            rdata = r
            if host_bus[1] == R.CTRL:                               # the host sees the enables it wrote
                rdata = (r & ~_mask(n)) | enable

        # 4. what the machines wrote to the page pins this clock
        asks = []
        for i, e in enumerate(core.last):
            if self.pages_en[i] and not (self.hold >> i) & 1:
                page = self._page_write(core.sm[i], e, self.page_pins[i])
                if page is not None:
                    self.page_pins[i] = page
                    asks.append((i, page))
        if "ask" in nxt:
            asks.append(nxt["ask"])                                 # the host's request wins over the program's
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
        elif engine == "rx":
            top = bool(core.sm[self.rx.sm].extctrl >> HOSTRX_TOP & 1)
            self.rx.word, self.rx.have = ((r >> 16) if top else r) & 0xFFFF, True
        if self.pg_busy and self.pg_jump == 1 and engine != "page_jump":
            self.pg_jump = 2                                        # the forced jump ran in this clock
        elif self.pg_busy and self.pg_jump == 2:
            self.hold &= ~(1 << self.pg_sm)
            self.pg_busy, self.pg_jump = False, 0
            self.swaps += 1
        if not self.pg_busy:
            for i in range(n):                                      # the lowest machine first
                if self.pend[i]:
                    self.pend[i] = False
                    self.pg_busy, self.pg_sm, self.pg_page = True, i, self.pend_page[i]
                    self.pg_word, self.pg_have, self.pg_jump = 0, False, 0
                    break
        if fetch is not None:
            what, addr = fetch
            if what == "page":
                self.pg_data, self.pg_have = self.mem[addr], True
            elif what == "tx":
                self.tx.word, self.tx.have = self.mem[addr], True
                self.tx.addr = (self.tx.addr + 1) % WORDS
                if self.tx.addr == self.tx.end:
                    self.tx.run = False
            else:
                self.mem[addr] = self.rx.word
                self.rx.have = False
                self.rx.addr = (self.rx.addr + 1) % WORDS
                if self.rx.addr == self.rx.end:
                    self.rx.run = False
        if self._ext_pending is not None:
            i, on = self._ext_pending
            self.pages_en[i] = on
            self._ext_pending = None
        if ext is not None:
            self._ext_pending = ext

        # 6. the host's writes to the store's registers
        if "mem" in nxt:
            self.mem[nxt["mem"][0]] = nxt["mem"][1]
        if "ahead" in nxt:
            self.ahead = nxt["ahead"]
        if "ptr" in nxt:
            self.ptr = nxt["ptr"]
        if "refill" in nxt:
            self.refill = nxt["refill"]
        if "stream" in nxt:
            nxt["stream"][0].load(nxt["stream"][1])
        return rdata

    @staticmethod
    def _page_write(sm, e, was):
        """The page a machine names with this clock's instruction, or None.
        Pins 27 to 31 are reached like the CRC unit's pins: by SET PINS and by
        side-set, when the base is one of them."""
        if not e.evaluated:
            return None
        instr = e.instr
        op, ds, hi, idx = instr >> 13, (instr >> 8) & 31, (instr >> 5) & 7, instr & 31
        mask = val = 0

        def pins(data, base, count):
            k = base - VPIN_PAGE_LSB
            if not 0 <= k < VPIN_PAGE_COUNT:
                return 0, 0
            return (_mask(count) << k) & 31, ((data & _mask(count)) << k) & 31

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
