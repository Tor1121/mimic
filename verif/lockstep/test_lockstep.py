"""Lockstep verification of mimic_core against the Python reference model.

Both are driven with the same inputs. After every clock edge every
architectural register in the RTL (program counters, scratch and shift
registers, counters, FIFO contents, IRQ flags, pad latches, sticky flags, ...)
must equal the model's. The combinational read data of the register bus is
compared on every cycle too, for a random address.

    make                          # default: 20 seeds x 4000 cycles
    make SEEDS=200 CYCLES=20000   # long run
"""

import collections
import os

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, RisingEdge, Timer

from mimic import regs as R
from mimic.isa import OP_NAMES
from mimic.store import MimicStore
from stimulus import Stimulus

N = 4
SEEDS = int(os.environ.get("SEEDS", "20"))
CYCLES = int(os.environ.get("CYCLES", "4000"))
SEED0 = int(os.environ.get("SEED0", "1"))


STORE_CONTENTS = [0] * 1024     # the store's memory on the model's side, for as long as the simulation runs
UPPER_CONTENTS = [0] * 1024     # ... and its second half


def u(sig):
    return int(sig.value)


def slices(value, width, count=N):
    mask = (1 << width) - 1
    return [(value >> (width * i)) & mask for i in range(count)]


def rtl_snapshot(dut, model):
    """Read the RTL state in the same shape as Mimic.snapshot()."""
    d = {"irq": u(dut.v_irq), "pad_out": u(dut.pads_out), "pad_oe": u(dut.pads_oe),
         "fdebug": u(dut.v_fdebug), "sm_enable": u(dut.v_sm_enable),
         "imem_ptr": u(dut.v_imem_ptr),
         "crc": u(dut.v_crc_now), "crc_reg": u(dut.v_crc_reg),
         "crc_seed": (u(dut.v_seed_a), u(dut.v_seed_b)), "crc_ctrl": u(dut.v_crc_ctrl),
         "crc_was_en": (u(dut.v_crc_ctl) >> 3) & 1, "vpin_out": u(dut.v_crc_ctl) & 7,
         "crc_owner": u(dut.v_crc_ctl) >> 4,
         "irq_pin_en": u(dut.irq_pin_en),     # (an output of the core: which signal the top level puts on uo_out[2])
         "pin_match": u(dut.v_pin_match), "match_q": u(dut.v_match_q)}
    pg, tx, rx = u(dut.v_st_pg), u(dut.v_st_tx), u(dut.v_st_rx)

    def stream(v):                          # (addr, end, machine, run, have, word)
        return (v >> 30, (v >> 20) & 1023, (v >> 18) & 3, (v >> 17) & 1, (v >> 16) & 1, v & 0xFFFF)
    d["store"] = {"ptr": u(dut.v_st_ptr), "refill": u(dut.v_st_refill), "ahead": u(dut.v_st_ahead),
                  "pages_en": u(dut.v_st_pages_en), "page_pins": tuple(slices(u(dut.v_st_page_pins), 5)),
                  "pend": u(dut.v_st_pend), "pend_page": tuple(slices(u(dut.v_st_pend_page), 5)),
                  "hold": u(dut.v_st_hold),
                  "wait": (u(dut.v_st_wait) >> 2, {0: 0, 1: 2, 2: 1, 3: 2}[u(dut.v_st_wait) & 3]),
                  "pg": (pg >> 31, (pg >> 29) & 3, (pg >> 24) & 31, (pg >> 18) & 63, (pg >> 17) & 1, pg & 0xFFFF,
                         (pg >> 16) & 1),
                  "tx": stream(tx), "rx": stream(rx),
                  "wide": (u(dut.v_st_wide) >> 16, u(dut.v_st_wide) & 0xFFFF),
                  "look": (u(dut.v_st_look) >> 2, (u(dut.v_st_look) >> 1) & 1, u(dut.v_st_look) & 1, u(dut.v_st_ans)),
                  "writes": (u(dut.v_st_writes) >> 1, u(dut.v_st_writes) & 1)}
    m = u(dut.v_mrx)                        # (prev, st, q, seen, alt, last, n1, valid, bit)
    d["mrx"] = (m & 1, (m >> 1) & 3, (m >> 3) & 7, (m >> 6) & 1, (m >> 7) & 7, (m >> 10) & 1,
                (m >> 11) & 1, (m >> 12) & 1, (m >> 13) & 1)
    fields = {"pc": (dut.v_pc, 5), "x": (dut.v_x, 32), "y": (dut.v_y, 32),
              "isr": (dut.v_isr, 32), "osr": (dut.v_osr, 32),
              "isr_cnt": (dut.v_isr_cnt, 6), "osr_cnt": (dut.v_osr_cnt, 6),
              "delay": (dut.v_delay, 5), "exec_instr": (dut.v_exec_instr, 16),
              "wdt_cnt": (dut.v_wdt_cnt, 24), "div_cnt": (dut.v_div_cnt, 16),
              "wdt_limit": (dut.v_wdt_limit, 24),
              "div_frac": (dut.v_div_frac, 8), "sync_prev": (dut.v_sync_prev, 1),
              "exec_valid": (dut.v_exec_valid, 1),
              "forced": (dut.v_forced, 1), "phase": (dut.v_phase, 1)}
    for name, (sig, width) in fields.items():
        for i, v in enumerate(slices(u(sig), width)):
            d[f"sm{i}.{name}"] = v
    for i, v in enumerate(slices(u(dut.v_cod), 9)):
        d[f"sm{i}.cod_rx_level"], d[f"sm{i}.cod_rx_run"] = v & 1, (v >> 1) & 7
        d[f"sm{i}.cod_tx_level"], d[f"sm{i}.cod_tx_run"] = (v >> 4) & 1, (v >> 5) & 7
        d[f"sm{i}.cod_tx_flip"] = v >> 8
    mem = slices(u(dut.v_fifo_mem), 32, 8 * N)
    tx_rd, rx_rd = slices(u(dut.v_tx_rd), 3), slices(u(dut.v_rx_rd), 3)
    tx_cnt, rx_cnt = slices(u(dut.v_tx_cnt), 4), slices(u(dut.v_rx_cnt), 4)
    for i in range(N):
        f = model.fifo[i]                   # join bits (compared via the config readback)
        tx_wrap = 7 if f.join_tx else 3
        rx_wrap = 7 if f.join_rx else 3
        rx_base = 0 if f.join_rx else 4
        d[f"sm{i}.tx"] = [mem[8 * i + ((tx_rd[i] + k) & tx_wrap)] for k in range(tx_cnt[i])]
        d[f"sm{i}.rx"] = [mem[8 * i + ((rx_base + ((rx_rd[i] + k) & rx_wrap)) & 7)]
                          for k in range(rx_cnt[i])]
    return d


class Lockstep:
    """Drives the RTL and the model with identical inputs and compares them."""

    def __init__(self, dut):
        self.dut = dut
        self.model = MimicStore()         # the model with the store around it (mimic_core has it inside)
        self.model.mem = STORE_CONTENTS   # one simulation, one memory: a new test finds what the last one left
        self.model.upper = UPPER_CONTENTS
        self.cycles = 0
        self.history = []       # recent (cycle, pads, bus) for failure reports
        self.coverage = collections.Counter()

    async def reset(self):
        dut = self.dut
        dut.rst_n.value = 0
        dut.bus_we.value = 0
        dut.bus_re.value = 0
        dut.bus_addr.value = 0
        dut.bus_wdata.value = 0
        dut.pads_in.value = 0
        for _ in range(3):
            await RisingEdge(dut.clk)
        await FallingEdge(dut.clk)
        dut.rst_n.value = 1
        self.model.reset()
        self.history.clear()
        # The registers as reset left them, before any clock: a reset value
        # that the first clock overwrites would otherwise never be looked at.
        await Timer(1, unit="ns")
        rtl, ref = rtl_snapshot(dut, self.model), self.model.snapshot()
        if rtl != ref:
            raise AssertionError("state in reset\n    " + "\n    ".join(
                f"{k}: rtl={rtl[k]!r} model={ref[k]!r}" for k in ref if rtl[k] != ref[k]))
        # a step begins just after a rising edge (so that it can set the pads
        # for the falling edge): let the first clock out of reset go by here
        await RisingEdge(dut.clk)
        await Timer(1, unit="ns")

    async def step(self, pads=0, bus=None, peek=None, mid=None):
        """One clock. Returns the bus read data for a read. mid: the pads at
        the falling edge in the middle of it, where the Manchester receiver
        takes its second sample; left out, they are still as they were."""
        dut, model = self.dut, self.model
        if mid is not None:
            dut.pads_in.value = mid
        await FallingEdge(dut.clk)
        dut.pads_in.value = pads
        dut.bus_we.value = int(bus is not None and bus[0] == "w")
        dut.bus_re.value = int(bus is not None and bus[0] == "r")
        if bus is not None:
            dut.bus_addr.value = bus[1]
            dut.bus_wdata.value = bus[2] if bus[0] == "w" else 0
        elif model.wait is not None:
            peek = None                   # a write waits: the host holds its address and data lines, as the SPI port does
        elif peek is not None:
            dut.bus_addr.value = peek
        await Timer(1, unit="ns")
        got = u(dut.bus_rdata)
        addr = bus[1] if bus is not None else peek
        if addr is not None:
            want = model.expect_read(addr, model.pin_vector(pads), bus)
            assert got == want, self.report(f"bus_rdata[0x{addr:02x}]: rtl={got:#x} model={want:#x}",
                                            pads, bus)
        irq_rtl, irq_model = u(dut.host_irq), int(model.host_irq())
        assert irq_rtl == irq_model, self.report(f"host_irq rtl={irq_rtl} model={irq_model}", pads, bus)

        model.step(pads, bus, mid)
        self.cover(bus)
        self.history.append((self.cycles, pads, bus))
        del self.history[:-12]
        await RisingEdge(dut.clk)
        await Timer(1, unit="ns")
        self.cycles += 1

        rtl = rtl_snapshot(dut, model)
        ref = model.snapshot()
        if rtl != ref:
            diff = [f"{k}: rtl={rtl[k]!r} model={ref[k]!r}" for k in ref if rtl[k] != ref[k]]
            raise AssertionError(self.report("state mismatch\n    " + "\n    ".join(diff), pads, bus))
        return got

    def cover(self, bus):
        """Functional coverage: count what the model did this cycle."""
        c = self.coverage
        for what in self.model.did:
            c["store " + what] += 1
        if self.model.linked:
            c["fifo_link"] += len(self.model.linked)
        c["edge_sync"] += len(self.model.edge_synced)
        c["status_held"] += self.model.status_held
        c["coder tx flip"] += self.model.cod_flips
        for what in self.model.coded:
            if what:
                c["coder " + what] += 1
        m = self.model
        if m.match_q:                       # pin 26, "the pads match", as the machines see it next clock
            c["pin match"] += 1
            if any(sm.jmp_pin == R.VPIN_MATCH or sm.in_base == R.VPIN_MATCH for sm in m.sm):
                c["pin match where a machine looks"] += 1
        if m.pin_match >> R.PIN_MATCH_MASK_LSB and not m.match_q:
            c["pin match not met"] += 1
        for what in m.mrx_did:
            c["mrx " + what] += 1
        for e in m.last:
            if e is not None and e.wdt_fire and e.coded == "rx wait":
                c["mrx end by watchdog"] += 1
        if m.crc_was_en:                    # the unit was enabled during this clock
            c["crc_enabled"] += 1
            if m.crc_ok:
                c["crc_ok"] += 1
            sent = any(e is not None and e.crc_sent for e in m.last)
            data = [e for e in m.last if e is not None and e.crc_bit >= 0]
            if sent:
                c["crc_send"] += 1
            elif data and not m.crc_send:
                if m.last[m.crc_owner] in data:
                    c["crc_data"] += 1
                if len(data) > 1 or m.last[m.crc_owner] not in data:
                    c["crc_not_the_owner"] += 1         # a shift by an attached machine that does not own the unit
            if m.crc_set:
                c["crc_set_b"] += 1
        for e in m.last:
            if e is not None and e.vpin_mask:
                c["crc_ctl_by_set" if e.instr >> 13 == 7 and not (e.instr >> 5) & 7 else "crc_ctl_by_sideset"] += 1
        for e in self.model.last:
            if e is None or not e.evaluated:
                continue
            op = e.instr >> 13
            name = OP_NAMES[op]
            if op == 4:
                name = "pull" if e.instr & 0x80 else "push"
            c[name] += 1
            if e.stalled:
                c[name + ".stall"] += 1
            if op == 0:
                c[f"jmp.cond{(e.instr >> 5) & 7}"] += 1
            if op == 1:
                c[f"wait.src{(e.instr >> 5) & 3}"] += 1
            if op == 3:
                c[f"out.dst{(e.instr >> 5) & 7}"] += 1
            if op == 5:
                c[f"mov.dst{(e.instr >> 5) & 7}"] += 1
            if e.push:
                c["rx_push"] += 1
            if e.pop:
                c["tx_pop"] += 1
                if not (op == 4 and e.instr & 0x80):
                    c["autopull_refill"] += 1
            if e.wdt_fire:
                c["wdt_fire"] += 1
            if e.pins_mask:
                c["pin_write"] += 1
            if e.dirs_mask:
                c["dir_write"] += 1
            if e.irq_set:
                c["irq_set"] += 1
            if e.irq_clr:
                c["irq_clr"] += 1
            if "exec_instr" in e.nxt:
                c["exec"] += 1
        for sm in self.model.sm:
            if sm.phase:
                c["phase_cycles"] += 1
            if sm.forced:
                c["forced_pending"] += 1
        if bus is not None:
            c["bus_" + bus[0]] += 1

    def report(self, what, pads, bus):
        lines = [f"cycle {self.cycles}: {what}", "  last inputs (cycle, pads, bus):"]
        lines += [f"    {h}" for h in self.history]
        lines.append(f"    now: pads={pads:#06x} bus={bus}")
        for i, e in enumerate(self.model.last):
            if e is not None and e.evaluated:
                from mimic.isa import disassemble
                lines.append(f"  sm{i} last evaluated {e.instr:04x} ({disassemble(e.instr)})"
                             f"{' STALL' if e.stalled else ''}")
        return "\n".join(lines)

    # Host-library bus interface, so directed tests reuse the model test code
    async def write(self, addr, data):
        await self.step(self.pads_now(), ("w", addr, data))

    async def read(self, addr):
        return await self.step(self.pads_now(), ("r", addr))

    def pads_now(self):
        return 0


async def start(dut):
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    ls = Lockstep(dut)
    await ls.reset()
    return ls


@cocotb.test()
async def reset_state(dut):
    """Every register comes out of reset equal to the model's reset state."""
    ls = await start(dut)
    for addr in range(128):
        await ls.step(0, None, peek=addr)


@cocotb.test()
async def crc_start_words(dut):
    """Back-to-back writes, and a new start word on the edge that enables the unit."""
    ls = await start(dut)
    instr = R.sm_reg(0, R.SM_INSTR)
    for addr, word in [(R.sm_reg(0, R.SM_PINCTRL), (24 << R.PINCTRL_SET_BASE_LSB) | (3 << R.PINCTRL_SET_COUNT_LSB)),
                       (R.sm_reg(0, R.SM_EXTCTRL), 1 << R.EXTCTRL_CRC_LSB),
                       (R.CRC_CTRL, 0xFFFFFFFF)]:
        await ls.write(addr, word)
        await ls.step()
        await ls.step()
    assert await ls.read(R.CRC_CTRL) == 0x707
    await ls.write(R.CRC_INIT_A, 0xFEDCBA00)
    await ls.write(R.CRC_INIT_B, 0xDEADBEEF)  # busy after a host write, ignored
    await ls.step()
    assert ls.model.crc_seed == [0xFEDCBA00, 0]
    await ls.write(R.CRC_INIT_B, 0xABCDEF00)
    await ls.step()
    await ls.step()
    for bank, seed in [(0, 0xFEDCBA00), (1, 0xABCDEF00)]:
        await ls.write(instr, 0xE001 | (bank << 2))
        await ls.step()
        await ls.step()
        assert await ls.read(R.CRC_REG) == seed
        await ls.write(instr, 0xE000)
        await ls.step()
    # SET takes effect on the same edge as the sequenced write. The first
    # OUT (left shift) uses the new value. SEND_INV inverts only the pin.
    await ls.write(R.CRC_INIT_A, 0x91428375)
    await ls.write(instr, 0xE003)
    await ls.write(instr, 0x6001)
    await ls.step()
    assert await ls.read(R.CRC_REG) == 0x228506EA
    await ls.reset()


@cocotb.test()
async def wide_tx_interrupted_between_halves(dut):
    """Wrap between halves, lose the port twice, then wait for FIFO space."""
    from mimic.isa import encode_pull
    ls = await start(dut)
    await ls.write(R.STORE_PTR, 1023)
    await ls.write(R.STORE_DATA, 0x5678)
    await ls.write(R.STORE_DATA, 0x1234)
    for i in range(4):
        await ls.write(R.sm_reg(2, R.SM_TXF), i)
    stream = (1 << 31) | (2 << 28) | (1 << R.STREAM_WIDE_LSB) | (1 << 16)
    await ls.write(R.STREAM_TX, stream | 1023)
    await ls.step()                         # read the low half
    await ls.write(R.STORE_DATA, 0xBAD0)    # another client of the macro
    await ls.step()                         # host read-ahead
    assert await ls.read(R.STREAM_TX) == stream
    assert ls.model.tx.have
    await ls.write(R.STORE_PTR, 1)
    await ls.step()
    assert await ls.read(R.STORE_DATA) == 0xBAD0
    assert await ls.read(R.STREAM_TX) == stream
    await ls.write(R.sm_reg(2, R.SM_INSTR), encode_pull())
    await ls.step()
    await ls.step()
    assert await ls.read(R.STREAM_TX) == (stream & 0x7FFFFFFF) | 1
    assert list(ls.model.fifo[2].tx) == [1, 2, 3, 0x12345678]
    # Equal pointers start a full traversal only in wide mode with RUN.
    await ls.write(R.STREAM_TX, stream | 1)
    await ls.step()
    await ls.step()
    assert await ls.read(R.STREAM_TX) == stream | 2
    assert ls.model.tx.have
    await ls.write(R.STREAM_TX, (stream & 0x7FFFFFFF) | 1)
    assert not ls.model.tx.run and not ls.model.tx.have


@cocotb.test()
async def exact_watchdogs(dut):
    """Each machine has its own threshold. Lower one in a live WAIT."""
    from mimic.isa import encode_wait, WAIT_PIN
    ls = await start(dut)
    wait = encode_wait(1, WAIT_PIN, 0)
    for sm, ticks in enumerate([1, 7, 999, 1 << 24]):
        vector = 12 + sm
        cfg = (1 << R.EXTCTRL_WDT_EXACT_LSB) | (1 << R.EXTCTRL_WDT_EN_LSB) | (vector << R.EXTCTRL_WDT_VEC_LSB)
        limit = R.sm_reg(sm, R.SM_WDT_LIMIT)
        for reg, word in [(limit, ticks - 1), (R.sm_reg(sm, R.SM_EXTCTRL), cfg)]:
            await ls.write(reg, word)
            await ls.step()
            await ls.step()
        await ls.write(R.sm_reg(sm, R.SM_INSTR), wait)
        if ticks == 1 << 24:
            for _ in range(10):
                await ls.step()
            await ls.write(limit, 2)
            await ls.step()
        else:
            for _ in range(ticks - 1):
                await ls.step()
        assert not ls.model.sm[sm].pc
        await ls.step()
        assert ls.model.sm[sm].pc == vector
        assert await ls.read(R.FDEBUG) & (1 << (R.FDEBUG_WDT_LSB + sm))


@cocotb.test()
async def pull_peek_stalled_and_refilled(dut):
    """No fall-through on a simultaneous push, even with a forced PEEK."""
    from mimic import isa
    ls = await start(dut)
    for i in range(4):
        instr, ctrl, tx = [R.sm_reg(i, k) for k in (R.SM_INSTR, R.SM_EXTCTRL, R.SM_TXF)]
        f, sm = ls.model.fifo[i], ls.model.sm[i]
        await ls.write(instr, isa.encode_peek())
        await ls.step()
        assert not sm.forced                           # disabled: a reserved word
        await ls.write(ctrl, 1 << R.EXTCTRL_TX_PEEK_LSB)
        await ls.step()
        await ls.step()
        await ls.write(instr, isa.encode_peek())
        await ls.step()
        assert sm.forced and (await ls.read(R.FDEBUG)) & (1 << (R.FDEBUG_TXSTALL_LSB + i))
        a, b = 0xAF2C35E0 + i, 0xED177410 + i
        await ls.write(tx, a)
        assert sm.forced and list(f.tx) == [a]
        await ls.write(tx, b)
        assert not sm.forced and sm.osr == a and list(f.tx) == [a, b]
        await ls.write(instr, isa.encode_out(isa.OUT_X, 12))
        await ls.write(instr, isa.encode_peek())
        assert sm.osr_cnt == 12
        await ls.write(instr, isa.encode_pull())
        assert sm.osr == a and sm.osr_cnt == 0 and list(f.tx) == [a, b]
        await ls.step()
        assert sm.osr == a and list(f.tx) == [b]
        await ls.write(R.sm_reg(i, R.SM_SHIFTCTRL), 1 << R.SHIFTCTRL_AUTOPULL_LSB)
        await ls.step()
        await ls.step()
        await ls.write(instr, isa.encode_pull())
        await ls.write(instr, isa.encode_peek())
        assert sm.osr == a and list(f.tx) == [b]     # normal PULL barrier
        await ls.step()
        assert sm.osr == b and list(f.tx) == [b]     # PEEK always reloads


@cocotb.test()
async def random_lockstep(dut):
    """Random programs, configurations, pad activity and host traffic."""
    ls = await start(dut)
    total = 0
    for seed in range(SEED0, SEED0 + SEEDS):
        await ls.reset()
        stim = Stimulus(seed, profile=os.environ.get("LOCKSTEP_PROFILE"))     # default: each seed picks one
        try:
            for op in stim.setup():
                await ls.step(0, op)
            for _ in range(CYCLES):
                pads, bus, peek, mid = stim.cycle()
                await ls.step(pads, bus, peek, mid)
        except AssertionError as e:
            raise AssertionError(f"seed {seed} ({stim.profile}): {e}") from None
        total += ls.cycles
        ls.cycles = 0
    dut._log.info(f"lockstep clean: {SEEDS} seeds, {total} cycles compared")
    cov = ls.coverage
    width = max(len(k) for k in cov)
    lines = [f"  {k:<{width}} {cov[k]:>8}" for k in sorted(cov)]
    dut._log.info("functional coverage (events seen):\n" + "\n".join(lines))
    expected = (["jmp", "wait", "in", "out", "push", "pull", "mov", "irq", "set",
                 "in.stall", "out.stall", "push.stall", "pull.stall", "wait.stall", "irq.stall",
                 "rx_push", "tx_pop", "autopull_refill", "wdt_fire", "exec", "pin_write",
                 "dir_write", "irq_set", "irq_clr", "phase_cycles", "forced_pending", "fifo_link",
                 "crc_enabled", "crc_ok", "crc_send", "crc_data", "crc_not_the_owner", "crc_set_b",
                 "crc_ctl_by_set", "crc_ctl_by_sideset", "edge_sync", "status_held",
                 "coder rx bit", "coder rx stuff", "coder rx end", "coder tx bit", "coder tx stuff",
                 "coder jmp held", "coder tx flip", "coder rx stuff of a level", "coder tx stuff of a level",
                 "coder rx manchester", "coder rx wait", "mrx start", "mrx bit", "mrx end", "mrx bit lost",
                 "mrx early", "mrx late", "mrx end by watchdog",
                 "pin match", "pin match where a machine looks", "pin match not met"]
                + [f"jmp.cond{i}" for i in range(8)] + [f"wait.src{i}" for i in range(4)]
                + [f"out.dst{i}" for i in range(8)] + [f"mov.dst{i}" for i in range(8)])
    holes = [k for k in expected if cov[k] == 0]
    assert not holes or SEEDS < 10, f"coverage holes: {holes}"


@cocotb.test()
async def linked_pipelines(dut):
    """FIFO links under load: every machine runs a short loop that pulls and
    pushes, most TX FIFOs are linked to the machine before, and the host
    writes linked TX FIFOs, reads linked RX FIFOs, changes join bits (which
    flushes) and switches links on and off while words are moving."""
    import random
    from mimic import isa
    ls = await start(dut)
    moved = conflicts = 0
    seeds = max(2, SEEDS // 2)
    for seed in range(SEED0, SEED0 + seeds):
        r = random.Random(1000 + seed)
        await ls.reset()

        async def w(addr, data):
            await ls.step(0, ("w", addr, data))
            if R.is_sequenced(addr):
                await ls.step(0, None)
                await ls.step(0, None)

        pull, push = isa.encode(isa.OP_PUSHPULL, 0xA0), isa.encode(isa.OP_PUSHPULL, 0x20)
        mov_isr_osr = isa.encode(isa.OP_MOV, (6 << 5) | 7)
        mov_isr_x = isa.encode(isa.OP_MOV, (6 << 5) | 1)
        stages = [
            ([mov_isr_x, push, isa.encode_jmp(isa.JMP_X_DEC, 0, r.choice([0, 0, 1, 3]))], 0),   # source
            ([pull, mov_isr_osr, push], 0),                                                     # pass on
            ([pull, isa.encode(isa.OP_MOV, (1 << 5) | 7, r.choice([0, 0, 2]))], 0),             # sink
            ([isa.encode(isa.OP_OUT, (2 << 5) | 0), isa.encode(isa.OP_IN, (2 << 5) | 0)], 3 << 16),   # auto
        ]

        def shiftctrl(base):
            j = r.random()
            return base | (1 << 30 if j < 0.12 else 1 << 31 if j < 0.24 else 0)

        for sm in range(4):
            prog, sc = r.choice(stages + [stages[1]] * 3 + [stages[3]])     # mostly machines that pass words on
            await w(R.IMEM_PTR, (1 << sm) << R.IMEM_PTR_MASK_LSB)
            for word in prog:
                await w(R.IMEM_DATA, word)
            await w(R.sm_reg(sm, R.SM_CLKDIV), r.choice([1, 1, 1, 2, 3]) << 16)
            await w(R.sm_reg(sm, R.SM_EXECCTRL), (len(prog) - 1) << 12)
            await w(R.sm_reg(sm, R.SM_SHIFTCTRL), shiftctrl(sc))
            await w(R.sm_reg(sm, R.SM_EXTCTRL), (r.random() < 0.9) << R.EXTCTRL_TXLINK_LSB)
        await w(R.CTRL, 0xF)

        for _ in range(CYCLES):
            bus = None
            if r.random() < 0.3:
                k, sm = r.random(), r.randrange(4)
                if k < 0.35:
                    bus = ("w", R.sm_reg(sm, R.SM_TXF), r.getrandbits(32))
                elif k < 0.70:
                    bus = ("r", R.sm_reg(sm, R.SM_RXF))
                elif k < 0.85:
                    bus = ("r", r.choice([R.FLEVEL, R.FSTAT, R.FDEBUG]))
                elif k < 0.90:
                    bus = ("w", R.sm_reg(sm, R.SM_SHIFTCTRL), shiftctrl(r.choice([0, 3 << 16])))
                elif k < 0.95:
                    bus = ("w", R.sm_reg(sm, R.SM_EXTCTRL), (r.random() < 0.8) << R.EXTCTRL_TXLINK_LSB)
                else:
                    bus = ("w", R.CTRL, r.choice([0xF, 0xF, r.getrandbits(4)]))
            # a clock in which the host is at a FIFO that a link would have used
            m = ls.model
            if bus is not None and bus[1] >= R.SM_BASE:
                sm, off = (bus[1] - R.SM_BASE) // R.SM_STRIDE, (bus[1] - R.SM_BASE) % R.SM_STRIDE
                dst = sm if off == R.SM_TXF and bus[0] == "w" else (sm + 1) % 4 if off == R.SM_RXF and bus[0] == "r" else None
                if dst is not None and m.sm[dst].txlink and not m.fifo[(dst - 1) % 4].rx_empty \
                        and not m.fifo[dst].tx_full:
                    conflicts += 1
            await ls.step(0, bus)
            moved += len(m.linked)
    dut._log.info(f"linked pipelines clean: {seeds} seeds, {moved} words moved by links, "
                  f"{conflicts} clocks in which the host took precedence")
    assert moved > seeds * CYCLES // 40 and conflicts > seeds * CYCLES // 1000


@cocotb.test()
async def store_under_load(dut):
    """The store (a study: docs/store-study.md) with everything it does going
    on at once. Machine 0 runs programs that ask for their next page with
    SET, machine 3 with side-set; machine 1 is fed by a stream out of the
    store and machine 2 feeds one into it, or has its words looked up; the host reads and writes the
    store, asks for pages, restarts streams and stops machines in between.
    Model and Verilog are compared after every clock, and at the end the
    whole memory is read back through both."""
    import random
    from mimic.asm import assemble_one
    from mimic.host import SMConfig
    from mimic.store import (EXTCTRL_PAGES_LSB, PAGE_LOAD, STORE_DATA, STORE_PTR, STREAM_RX, STREAM_TX)
    ls = await start(dut)
    seeds = max(2, SEEDS // 2)
    seen = collections.Counter()
    for seed in range(SEED0, SEED0 + seeds):
        r = random.Random(2000 + seed)
        await ls.reset()
        pads = [r.getrandbits(16)]

        async def step(bus=None):
            if r.random() < 0.3:
                pads[0] = r.getrandbits(16)
            got = await ls.step(pads[0], bus, peek=r.choice([None, STORE_PTR, PAGE_LOAD, STREAM_TX, R.FSTAT]))
            for what in ls.model.did:
                seen[what] += 1
            return got

        async def w(addr, data):
            await step(("w", addr, data))
            for _ in range(2 if R.is_sequenced(addr) else 1 if addr in (STORE_PTR, STORE_DATA) else 0):
                await step()

        async def setup(sm, prog, cfg):
            await w(R.IMEM_PTR, (1 << (R.IMEM_PTR_MASK_LSB + sm)))
            for word in prog.instructions:
                await w(R.IMEM_DATA, word)
            for off, val in ((R.SM_CLKDIV, cfg.clkdiv), (R.SM_EXECCTRL, cfg.execctrl), (R.SM_SHIFTCTRL, cfg.shiftctrl),
                             (R.SM_PINCTRL, cfg.pinctrl), (R.SM_EXTCTRL, cfg.extctrl)):
                await w(R.sm_reg(sm, off), val)
            await w(R.sm_reg(sm, R.SM_INSTR), 0)

        # the pages: 0..15 for machine 0 (they name the next with SET), 16..31 for machine 3 (with side-set)
        def page_set(nxt, spin):
            return assemble_one(".program p\n set x, %d\nspin:\n jmp x-- spin\n mov pins, x\n set pins, %d [%d]\n"
                                % (spin, nxt, r.randrange(4)))

        def page_side(nxt, spin):
            return assemble_one(".program q\n.side_set 4 opt\n set y, %d\nspin:\n jmp y-- spin\n nop side %d\n"
                                % (spin, nxt))
        await w(STORE_PTR, 0)
        for page in range(32):
            prog = page_set(r.randrange(16), r.randrange(1, 20)) if page < 16 else page_side(r.randrange(16), r.randrange(1, 20))
            for word in prog.instructions + [0] * (32 - len(prog.instructions)):
                await w(STORE_DATA, word)
        first = page_set(r.randrange(16), 3)
        c = SMConfig.for_program(first)
        c.set_out_pins(8, 4).set_set_pins(27, 5).set_wrap(0, 31).set_clkdiv_int_frac(r.choice([1, 1, 2, 3]))
        c._field("extctrl", EXTCTRL_PAGES_LSB, 1, 1)
        await setup(0, first, c)
        side = page_side(r.randrange(16), 3)
        c = SMConfig.for_program(side)
        c.set_sideset_pins(27).set_wrap(0, 31).set_clkdiv_int_frac(r.choice([1, 2]))
        c._field("extctrl", EXTCTRL_PAGES_LSB, 1, 1)
        await setup(3, side, c)
        eat = assemble_one(".program eat\n out pins, 16 [%d]\n" % r.randrange(3))
        c = SMConfig.for_program(eat)
        c.set_out_pins(12, 4).set_out_shift(bool(r.getrandbits(1)), True, 16).set_wrap(0, 0)
        await setup(1, eat, c)
        # (the `pull` takes away the answers when the store is told to look its words up)
        feed = assemble_one(".program feed\n in pins, 16 [%d]\n pull noblock\n" % r.randrange(3))
        c = SMConfig.for_program(feed)
        c.set_in_pins(0).set_in_shift(bool(r.getrandbits(1)), True, 16).set_wrap(0, 1)
        if r.getrandbits(1):
            c.set_host_width(16, rx_top=True)
        await setup(2, feed, c)
        await w(STREAM_TX, r.randrange(1024) | (r.randrange(1024) << 16) | (1 << 28) | (1 << 31))
        await w(STREAM_RX, 512 | (1023 << 16) | (2 << 28) | (1 << 31))        # into the half that holds no page in use
        await w(R.CTRL, 0b1111)

        for _ in range(CYCLES):
            k = r.random()
            if k < 0.80:
                await step()
            elif k < 0.84:
                await step(("r", r.choice([STORE_PTR, STORE_DATA, PAGE_LOAD, STREAM_TX, STREAM_RX])))
            elif k < 0.87:
                await step(("w", STORE_DATA, r.getrandbits(16)))
            elif k < 0.88:
                await step(("w", STORE_PTR, r.randrange(1024)))
            elif k < 0.883:
                await step(("w", PAGE_LOAD, r.randrange(32) | (r.choice([0, 0, 3, 3, 1, 2]) << 8)))
            elif k < 0.895:
                await step(("r", R.sm_reg(r.randrange(4), R.SM_ADDR)))
            elif k < 0.905:
                await step(("w", r.choice([STREAM_TX, STREAM_RX]),
                            r.randrange(1024) | (r.randrange(1024) << 16) | (r.choice([1, 2]) << 28) | (r.getrandbits(1) << 31)
                            | (r.getrandbits(1) << R.STREAM_LOOK_LSB) | (r.getrandbits(1) << R.STREAM_BYTES_LSB)))
            elif k < 0.915:
                await step(("w", R.CTRL, r.getrandbits(4) | 0b1001))
            elif k < 0.93:
                await step(("r", R.sm_reg(r.randrange(4), R.SM_RXF)))
            elif k < 0.945:
                await step(("w", R.sm_reg(r.randrange(4), R.SM_TXF), r.getrandbits(32)))
            elif k < 0.955:
                await step(("w", R.IMEM_DATA, r.getrandbits(16)))             # the host loads a program meanwhile
            elif k < 0.96:
                await step(("w", R.IMEM_PTR, r.getrandbits(12)))
            else:
                await step(("r", r.randrange(0x60)))

        # the whole memory, through the host's port, on both sides (every read is compared)
        await w(R.CTRL, 0)
        await w(STREAM_TX, 0)
        await w(STREAM_RX, 0)
        for _ in range(120):
            await step()
        await w(STORE_PTR, 0)
        total = 0
        for _ in range(1024):
            total += await ls.step(0, ("r", STORE_DATA))
            await ls.step(0, None)
        assert total, "an empty memory would prove little"
    dut._log.info("store under load, %d seeds:\n" % seeds + "\n".join("  %-38s %6d" % kv for kv in sorted(seen.items())))
    need = ["page asked by a program", "page asked by the host", "swap done", "engine: tx", "engine: rx", "engine: page_word",
            "engine and host in one clock", "macro: host write", "macro: read ahead", "engine: look_tx", "macro: look",
            "host write waits", "host write still waits", "host write made again"]
    assert all(seen[k] > 20 for k in need), {k: seen[k] for k in need}


@cocotb.test()
async def store_stream_in_to_its_last_word(dut):
    """The stream into the store at its full rate, a word a clock, down to
    the last word. In the clock in which one word goes into the memory the
    next may be taken from the queue only if there is room for it after the
    one in hand: with two addresses left, yes; with one, no. The random run
    above seldom ends a stream at full rate, and a fault planted in that
    comparison (two for three) went unnoticed there. Here every length from
    1 to 9 is run with the queue full at the start, alone and with the host
    at the store's port in the clocks that matter."""
    import random
    from mimic.asm import assemble_one
    from mimic.host import SMConfig
    from mimic.store import STORE_DATA, STORE_PTR, STREAM_RX
    ls = await start(dut)
    r = random.Random(4242)
    took = 0
    for host_in_the_way in (False, True):
        for length in range(1, 10):
            await ls.reset()

            async def w(addr, data):
                await ls.step(0x5A5A, ("w", addr, data))
                for _ in range(2 if R.is_sequenced(addr) else 1 if addr in (STORE_PTR, STORE_DATA) else 0):
                    await ls.step(0x5A5A)

            feed = assemble_one(".program feed\n in pins, 16\n")            # a word into the queue on every clock
            c = SMConfig.for_program(feed)
            c.set_in_pins(0).set_in_shift(False, True, 16).set_wrap(0, 0)
            await w(R.IMEM_PTR, 1 << (R.IMEM_PTR_MASK_LSB + 2))
            await w(R.IMEM_DATA, feed.instructions[0])
            for off, val in ((R.SM_CLKDIV, c.clkdiv), (R.SM_EXECCTRL, c.execctrl), (R.SM_SHIFTCTRL, c.shiftctrl),
                             (R.SM_PINCTRL, c.pinctrl), (R.SM_EXTCTRL, c.extctrl)):
                await w(R.sm_reg(2, off), val)
            await w(R.sm_reg(2, R.SM_INSTR), 0)
            await w(R.CTRL, 0b0100)
            for _ in range(8):                                               # the queue fills and the machine waits
                await ls.step(0x5A5A)
            await w(STREAM_RX, 100 | ((100 + length) << 16) | (2 << 28) | (1 << 31))
            for k in range(length + 12):
                bus = None
                if host_in_the_way and r.random() < 0.4:
                    bus = r.choice([("r", STORE_DATA), ("w", STORE_DATA, r.getrandbits(16)), ("r", STREAM_RX),
                                    ("r", R.sm_reg(2, R.SM_RXF))])
                await ls.step(r.getrandbits(16), bus)
                took += "engine: rx" in ls.model.did
            assert not ls.model.rx.run, "the stream did not end"
    dut._log.info("streams into the store to their last word: %d words taken by the engine" % took)
    assert took >= 2 * sum(range(1, 10)) - 40



@cocotb.test()
async def store_looks_words_up(dut):
    """A machine that asks the store for the word at whatever is on its
    pins, again and again, as fast as the answers come: `in pins`, `push`,
    `pull`, `mov pins`. Words and bytes; the host at the bus and at the
    store's port meanwhile, taking questions out of the queue, putting
    words of its own in among the answers, and switching the looking up
    off and on; a stream out of the store to the same machine beside it.
    Model and Verilog are compared after every clock. The memory is filled
    beforehand and read back at the end: a look-up must not have changed
    it."""
    import random
    from mimic.asm import assemble_one
    from mimic.host import SMConfig
    from mimic.store import STORE_DATA, STORE_PTR, STREAM_RX, STREAM_TX
    ls = await start(dut)
    seeds = max(2, SEEDS // 4)
    asked = answered = 0
    for seed in range(SEED0, SEED0 + seeds):
        r = random.Random(7000 + seed)
        await ls.reset()

        async def w(addr, data):
            await ls.step(r.getrandbits(16), ("w", addr, data))
            for _ in range(2 if R.is_sequenced(addr) else 1 if addr in (STORE_PTR, STORE_DATA) else 0):
                await ls.step(r.getrandbits(16))

        words = [r.getrandbits(16) for _ in range(1024)]
        await w(STORE_PTR, 0)
        for word in words:
            await w(STORE_DATA, word)
        ask = assemble_one(".program ask\n in pins, 16\n push block\n pull block\n mov pins, osr [%d]\n" % r.randrange(3))
        c = SMConfig.for_program(ask)
        c.set_in_pins(0).set_out_pins(8, 8).set_in_shift(bool(r.getrandbits(1)), False, 32).set_wrap(0, 3)
        c.set_clkdiv_int_frac(r.choice([1, 1, 1, 2]))
        if r.getrandbits(1):
            c.set_host_width(16, rx_top=True)
        await w(R.IMEM_PTR, 1 << (R.IMEM_PTR_MASK_LSB + 2))
        for word in ask.instructions:
            await w(R.IMEM_DATA, word)
        for off, val in ((R.SM_CLKDIV, c.clkdiv), (R.SM_EXECCTRL, c.execctrl), (R.SM_SHIFTCTRL, c.shiftctrl),
                         (R.SM_PINCTRL, c.pinctrl), (R.SM_EXTCTRL, c.extctrl)):
            await w(R.sm_reg(2, off), val)
        await w(R.sm_reg(2, R.SM_INSTR), 0)
        look = (1 << 31) | (1 << R.STREAM_LOOK_LSB) | (2 << 28)
        await w(STREAM_RX, look | (r.getrandbits(1) << R.STREAM_BYTES_LSB))
        await w(R.CTRL, 0b0100)
        for _ in range(CYCLES):
            k, bus = r.random(), None
            if k < 0.05:
                bus = ("r", r.choice([STREAM_RX, STORE_DATA, STORE_PTR, R.FSTAT, R.FLEVEL]))
            elif k < 0.07:
                bus = ("r", R.sm_reg(2, R.SM_RXF))                          # the host takes a question away
            elif k < 0.09:
                bus = ("w", R.sm_reg(2, R.SM_TXF), r.getrandbits(32))       # ... or puts in a word of its own
            elif k < 0.10:
                # (always with LOOK: an ordinary stream in would write the memory, rightly)
                bus = ("w", STREAM_RX, (look if r.random() < 0.8 else
                                        r.getrandbits(32) & ~(3 << 28) | (2 << 28) | (1 << R.STREAM_LOOK_LSB)
                                        | (r.choice([0, 1, 1, 1]) << 31))
                       | (r.getrandbits(1) << R.STREAM_BYTES_LSB))
                bus = bus[:2] + (bus[2] & ~(1 << R.STREAM_WRITES_LSB),)     # (never with WRITES: that is the next test)
            elif k < 0.105:
                first = r.randrange(1024)                                   # a short one: it goes before the answers
                bus = ("w", STREAM_TX, first | ((first + r.randrange(1, 6)) % 1024 << 16) | (2 << 28) | (1 << 31))
            elif k < 0.11:
                bus = ("w", STORE_PTR, r.randrange(1024))
            elif k < 0.30 and r.random() < 0.5:
                bus = ("r", r.randrange(0x60))                              # a burst of the host on the bus
            await ls.step(r.getrandbits(16), bus)
            asked += "macro: look" in ls.model.did
            answered += "engine: look_tx" in ls.model.did
        await w(R.CTRL, 0)
        await w(STREAM_TX, 0)
        await w(STREAM_RX, 0)
        for _ in range(20):
            await ls.step(0)
        await w(STORE_PTR, 0)
        back = []
        for _ in range(1024):
            back.append(await ls.step(0, ("r", STORE_DATA)))
            await ls.step(0, None)
        assert back == words, "the memory changed while words were looked up"
    dut._log.info("look-ups, %d seeds: %d questions looked up, %d answers written" % (seeds, asked, answered))
    assert answered > seeds * CYCLES // 12


@cocotb.test()
async def store_written_at_addresses(dut):
    """A machine that pushes whatever is on its pins, 27 bits to a word, as
    fast as the store takes them, with STREAM_RX told to look up and to
    write: bit 26 of each word, a pin like the others, says whether it is
    a write of bits 15..0 at the address in bits 25..16 or a question.
    The host is at the bus and at the store's port meanwhile, writes words
    of its own, takes words out of the queue, and switches the writing and
    the looking up off and on; a stream out of the store runs to the same
    machine beside it. Model and Verilog are compared after every clock,
    and at the end the whole memory is read back through both."""
    import random
    from mimic.asm import assemble_one
    from mimic.host import SMConfig
    from mimic.store import STORE_DATA, STORE_PTR, STREAM_RX, STREAM_TX
    ls = await start(dut)
    seeds = max(4, SEEDS // 4)
    seen = collections.Counter()
    for seed in range(SEED0, SEED0 + seeds):
        r = random.Random(9000 + seed)
        await ls.reset()
        m = seed % 4                                                    # each machine in turn

        async def w(addr, data):
            await ls.step(r.getrandbits(16), ("w", addr, data))
            for _ in range(2 if R.is_sequenced(addr) else 1 if addr in (STORE_PTR, STORE_DATA) else 0):
                await ls.step(r.getrandbits(16))

        await w(STORE_PTR, 0)
        for _ in range(1024):
            await w(STORE_DATA, r.getrandbits(16))
        ram = assemble_one(".program ram\n in pins, 16\n in pins, 11\n push block\n pull noblock [%d]\n mov pins, osr\n"
                           % r.randrange(3))
        c = SMConfig.for_program(ram)
        c.set_in_pins(0).set_out_pins(8, 8).set_in_shift(bool(r.getrandbits(1)), False, 32).set_wrap(0, 4)
        c.set_clkdiv_int_frac(r.choice([1, 1, 1, 2]))
        if r.getrandbits(1):
            c.set_host_width(16, rx_top=True)
        await w(R.IMEM_PTR, 1 << (R.IMEM_PTR_MASK_LSB + m))
        for word in ram.instructions:
            await w(R.IMEM_DATA, word)
        for off, val in ((R.SM_CLKDIV, c.clkdiv), (R.SM_EXECCTRL, c.execctrl), (R.SM_SHIFTCTRL, c.shiftctrl),
                         (R.SM_PINCTRL, c.pinctrl), (R.SM_EXTCTRL, c.extctrl)):
            await w(R.sm_reg(m, off), val)
        await w(R.sm_reg(m, R.SM_INSTR), 0)
        both = (1 << 31) | (1 << R.STREAM_LOOK_LSB) | (1 << R.STREAM_WRITES_LSB) | (m << 28)
        await w(STREAM_RX, both)
        await w(R.CTRL, 1 << m)
        for _ in range(CYCLES):
            k, bus = r.random(), None
            if k < 0.05:
                bus = ("r", r.choice([STREAM_RX, STORE_DATA, STORE_PTR, R.FSTAT, R.FLEVEL]))
            elif k < 0.07:
                bus = ("r", R.sm_reg(m, R.SM_RXF))                          # the host takes a word away
            elif k < 0.09:
                bus = ("w", R.sm_reg(m, R.SM_TXF), r.getrandbits(32))       # ... or puts in a word of its own
            elif k < 0.10:
                bus = ("w", STREAM_RX, both if r.random() < 0.7 else
                       r.getrandbits(32) & ~(3 << 28) | (m << 28) | (r.choice([0, 1, 1, 1]) << 31))
            elif k < 0.105:
                first = r.randrange(1024)
                bus = ("w", STREAM_TX, first | ((first + r.randrange(1, 6)) % 1024 << 16) | (m << 28) | (1 << 31))
            elif k < 0.11:
                bus = ("w", STORE_PTR, r.randrange(1024))
            elif k < 0.16:
                bus = ("w", STORE_DATA, r.getrandbits(16))                  # the host writes the memory too
            elif k < 0.30 and r.random() < 0.5:
                bus = ("r", r.randrange(0x60))                              # a burst of the host on the bus
            await ls.step(r.getrandbits(16), bus)
            for what in ls.model.did:
                seen[what] += 1
            if bus is not None and bus[1] == STORE_DATA and bus[0] == "w" and ls.model.rx.wr:
                seen["the host's write with a program's write waiting"] += 1
            if "macro: write at an address" in ls.model.did and ls.model.refill:
                seen["a program's write at the address the host's pointer is at"] += 1
            if "macro: write at an address" in ls.model.did:
                seen["machine %d writes" % m] += 1
        await w(R.CTRL, 0)
        await w(STREAM_TX, 0)
        await w(STREAM_RX, 0)
        for _ in range(20):
            await ls.step(0)
        await w(STORE_PTR, 0)
        for _ in range(1024):
            await ls.step(0, ("r", STORE_DATA))
            await ls.step(0, None)
    dut._log.info("writes at addresses, %d seeds:\n" % seeds + "\n".join("  %-48s %6d" % kv for kv in sorted(seen.items())))
    need = ["macro: write at an address", "macro: look", "engine: look_tx", "macro: host write", "macro: rx_store",
            "the host's write with a program's write waiting"] + ["machine %d writes" % k for k in range(min(4, seeds))]
    assert seen["a program's write at the address the host's pointer is at"] >= 1, seen
    assert all(seen[k] > 20 for k in need), {k: seen[k] for k in need}


@cocotb.test()
async def store_write_then_question(dut):
    """A write at an address and a question for it, pushed in two clocks
    running, and what the host can do to them meanwhile. The clocks are
    part of what the page states (docs/registers.md, "The store"): the word
    is in the store two clocks after its push, and the answer to a
    question pushed in the very next clock is with the program five clocks
    after that push, one more than for a question alone, because the store
    takes one word at a time. A write of STORE_DATA by the host in the
    clock the store wants the memory puts the machine's write two clocks
    later: the host's write, then the reading ahead that follows it. A
    page swap of another machine: one clock. A write of STREAM_RX in the
    clock the store takes the word drops the word. (Written by a second AI
    tool in its review of the branch; the clocks it expected were the ones
    the page gave then, which were not exact.)"""
    from mimic.asm import assemble_one
    ls = await start(dut)
    program = assemble_one("""
    .program pair
        pull block
        mov isr, osr
        push block          ; the write
        push block          ; ISR is empty again: the question, what is at 0?
        pull block
    done:
        jmp done
    """)
    mode = 0xc4000000                                   # running, looking up, writes, machine 0
    seen = {}
    for case in ("idle", "host", "rearm", "page"):
        await ls.reset()

        async def write(reg, data):
            await ls.step(bus=("w", reg, data))
            for _ in range(2):
                await ls.step()

        await write(R.STORE_PTR, 0)
        await write(R.STORE_DATA, 7)
        await write(R.IMEM_PTR, 1 << R.IMEM_PTR_MASK_LSB)
        for instr in program.instructions:
            await write(R.IMEM_DATA, instr)
        await write(R.sm_reg(0, R.SM_TXF), 0x04000013)  # write 0x13 at address 0
        await write(R.STREAM_RX, mode)
        await ls.step(bus=("w", R.CTRL, 1))
        for _ in range(12):
            if ls.model.sm[0].pc == 3:
                break
            await ls.step()
        assert ls.model.sm[0].pc == 3 and list(ls.model.fifo[0].rx) == [0x04000013]
        stored = pulled = None
        for t in range(1, 14):
            bus = None
            if case == "host" and t == 2:
                bus = ("w", R.STORE_DATA, 9)
            if case == "rearm" and t == 1:
                bus = ("w", R.STREAM_RX, mode)
            if case == "page" and t == 1:
                bus = ("w", R.PAGE_LOAD, 0x101)
            await ls.step(bus=bus)
            if stored is None and ls.model.mem[0] == 19:
                stored = t
            if pulled is None and ls.model.sm[0].pc == 5:
                pulled = t - 1
        await write(R.STORE_PTR, 0)
        memory = await ls.step(bus=("r", R.STORE_DATA))
        seen[case] = (stored, pulled, ls.model.sm[0].osr, memory)
    dut._log.info("write then question (clocks to the store, clocks from the question to the pull, answer, memory): %s" % seen)
    assert seen["idle"] == (2, 5, 0x00130013, 19)
    assert seen["host"] == (4, 7, 0x00130013, 19)
    assert seen["page"] == (3, 7, 0x00130013, 19)
    assert seen["rearm"] == (None, 4, 0x00070007, 7)        # the write dropped, the question answered with the old word
