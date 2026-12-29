"""Register contracts. Run the package scenarios with pytest and Icarus."""
import pathlib
import shutil
import subprocess

import pytest

from mimic.model import Mimic, MRX_DATA, MRX_PRE, mrx_sample
from mimic.store import MimicStore, StoreBus, StoreHost

ROOT = pathlib.Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def package(tmp_path_factory):
    if not all(shutil.which(tool) for tool in ("iverilog", "vvp")):
        pytest.skip("Icarus Verilog required for package tests")
    image = tmp_path_factory.mktemp("registers") / "chip"
    subprocess.run(["iverilog", "-g2012", "-Isrc", "-s", "register_promises", "-o", image,
                    *sorted(ROOT.glob("src/mimic_*.v")), *ROOT.glob("src/tt_*.v"),
                    "test/register_promises.sv"], cwd=ROOT, check=True)
    return image


@pytest.mark.parametrize("case", (
    "timeouts gap receiver modes bank streams link match lookup crc page flush edge narrow "
    "quad old_map self reset_store collision link_flush page_time host_gap "
    "source_flush stream_flush lookup_flush old_top old_poly old_side"
).split())
def test_package(package, case):
    subprocess.run(["vvp", package, "+case=" + case], check=True)


def test_registers():
    m = Mimic()
    assert m.read(9) == 0x01200404
    assert m.read(1) == 0x0F000F00
    for a, mask in [(6, 65535), (11, 65535), (12, 31), (17, 65535), (18, 255),
                    (19, 65535), (24, 0x707), (26, 4095), (96, 0xffffffff), (103, 0xffffffff)]:
        assert m.read(a) == 0
        m.write(a, -1)
        assert m.read(a) == mask
        m.write(a, 0)
    m.write(5, 0xff)
    m.write(4, 0xa5)
    assert m.read(4) == 0x5a and m.read(10) == 0xaf0
    for n in range(4):
        base = 32 + 16*n
        assert m.read(base+8) == 0
        m.write(base+4, 0xe03b)  # SET X,27
        m.step()
        m.write(base+4, 0xe04d)
        m.step()
        assert (m.read(base+9), m.read(base+10)) == (27, 13)
        m.write(base+4, 31)
        m.step()
        assert m.read(base+3) == 31
        m.write(base+3, 0)
        assert m.read(base+3) == 31
    m.write(15, 0x51f)
    m.write(16, 0xfeed1234)
    m.write(16, 0x5678)
    assert m.read(15) == 0x501
    for n in (0, 2):
        assert m.read(36 + n*16) == 0x1234
        m.write(36 + n*16, 0)
        m.step()
        assert m.read(36 + n*16) == 0x5678
    for n in (1, 3):
        assert m.read(36 + n*16) != 0x1234


def test_fifo_fields():
    m = Mimic()
    for n in range(4):
        base = 32 + 16*n
        m.read(base+7)
        for k in range(5):
            m.write(base+6, k)
        for k in range(n+1):
            m.write(base+4, 0x8020)
            m.step()
    assert m.read(1) == 0x000f0008
    assert m.read(3) == 0x44342414
    assert m.read(2) == 0x000f0f00
    assert m.read(10) == 15
    m.write(2, 0x00050300)
    assert m.read(2) == 0x000a0c00
    for n in range(4):
        m.write(34+16*n, 1 << 30)
        assert m.read(3) & (255 << (8*n)) == 0


def test_sequencer_window():
    # A raw bus can do what SPI cannot, including replacing the address.
    for gap in (1, 2, 3):
        m = Mimic()
        m.step(bus=("w", 11, 5))
        assert m.inte == 0
        for _ in range(gap-1):
            m.step()
        m.step(bus=("w", 11, 9))
        assert m.inte == 5
        m.step()
        assert m.inte == (9 if gap == 3 else 5)


def test_store_bus_priority():
    m = MimicStore()
    b = StoreBus(m)
    b.write(28, 0xbeef)
    b.write(30, 0x80010000)
    m.step()  # fetch
    assert m.step(bus=("r", 1)) == 0x0f000f00
    assert not m.fifo[0].tx
    m.step()
    assert list(m.fifo[0].tx) == [0xbeefbeef]


def test_study_capacity():
    m = MimicStore()
    b = StoreBus(m)
    h = StoreHost(b)
    # Equal addresses. The study's 1024 samples require multiple commands.
    with pytest.raises(ValueError, match="1023"):
        h.stream_rx(0, 0, 1024)
    b.write(31, 0x80000000)  # Exercise the raw encoding even though the host rejects it.
    assert b.read(31) == 0
    with pytest.raises(ValueError, match="1023"):
        h.stream_tx(0, 0, 1024)
    b.write(30, 0x80000000)
    assert b.read(30) == 0
    h.stream_rx(0, 1, 1023)
    assert b.read(31) == 0x80000001


def test_last_tick():
    for limit in (0, 4095, 4096, 0xffffff):
        for ready in (0, 1):
            m = Mimic()
            m.set_by_hand = True
            m.sm_enable = m.sync_bypass = 1
            s = m.sm[0]
            s.extctrl = 0x403f0000
            s.wdt_limit = limit
            m.imem[0][0] = 0x2080
            if limit:
                s.wdt_cnt = limit-1
                m.step()
                assert s.pc == 0 and s.wdt_cnt == limit
            m.step(ready)
            assert s.pc == (1 if ready else 31)
            assert s.wdt_cnt == 0


def test_mrx_boundaries():
    for n in (5, 6, 7):
        # Rising midpoint after a one. The intermediate falling edge
        # has already been sampled.
        state = (0, MRX_PRE, 0, 0, n, 1)
        assert (mrx_sample(state, 1)[1] == "start") == (n >= 6)
    for q, delta in ((0, 5), (5, 4), (12, 4), (36, 6), (43, 6), (44, 5)):
        state = (0, MRX_DATA, q, 0, 7, 1)
        after, event, _ = mrx_sample(state, 1, 2)
        assert event == ("bit", 1) and after[2] == (q+delta) % 48


def test_page_contents():
    m = MimicStore()
    b = StoreBus(m)
    h = StoreHost(b)
    words = [0xe020+i for i in range(32)]
    h.store_write(992, words)
    for op in (0xe037, 0xe04b, 0xa0c1, 0xa0e2, 0x8020, 0xa0c1):
        b.write(0x54, op)
        m.step()
    b.write(0x56, 99)
    before = [b.read(a) for a in (0x50, 0x51, 0x52, 0x55, 0x58, 0x59, 0x5a, 0x5b, 0x5c, 3)]
    assert before[-5:] == [23, 11, 23, 11, 0x11000000]
    h.page_load(3, 31)
    assert h.page_busy() == 8
    b.idle(100)
    assert h.page_busy() == 0
    assert m.imem[3] == words and b.read(0x53) == 0
    assert before == [b.read(a) for a in (0x50, 0x51, 0x52, 0x55, 0x58, 0x59, 0x5a, 0x5b, 0x5c, 3)]
    assert b.read(0x57) == 23
    b.write(0x54, 0x80a0)
    m.step()
    assert b.read(0x5c) == 99


def test_measured():
    from test_isa_claims import machine
    from mimic.host import SMConfig

    for op in ("mov exec, x", "out exec, 16"):
        m, sm = machine(f"{op} [2]\nset y, 3")
        m.pio_compat = 64
        sm.osr = sm.x = 0xe047
        sm.osr_cnt = 0
        m.step()
        assert m._bus_read(36, {}, 0) == 0xe043
        assert sm.exec_valid and sm.delay == 2
        m.step()
        m.step()
        assert sm.y == 0 and sm.delay == 0
        m.step()
        assert sm.y == 7
    m, sm = machine("out x, 5\nnop", SMConfig().set_out_shift(True, True, 4))
    m.pio_compat = 64
    sm.osr_cnt = 0
    m.fifo[0].tx.append(54)
    m.step()
    assert sm.osr_cnt == 5
    m.step()
    assert sm.osr_cnt == 0 and sm.osr == 54
    m, sm = machine("set x, 1 [7]\nnop")
    m.pio_compat = 64
    m.step(bus=("w", 36, 0xe047))
    m.step()
    assert sm.delay == 7 and sm.y == 7
    m, sm = machine("mov pindirs, !null\nwait 1 jmppin + 0", SMConfig().set_out_pins(0, 4))
    m.pio_compat = 128
    m.step()
    m.step()
    assert not m.pads_oe and sm.pc == 2


def test_page_turns():
    # Page zero asks for itself immediately. Check *every* handoff.
    for fair in (0, 1):
        m = MimicStore()
        b = StoreBus(m)
        b.write(107, fair)
        b.write(28, 0xe000)
        for n in range(4):
            b.write(37+16*n, (5 << 26) | (27 << 5))
            b.write(40+16*n, 1 << 29)
        b.write(16, 0xe000)
        b.write(0, 15)
        m.step()
        assert m.hold == 15
        for k in range(8):
            n = k % (4 if fair else 2)
            assert m.pg_sm == n
            b.idle(98)
            assert m.hold == 15
            m.step()
            assert m.hold == 15 ^ (1 << n)


def test_port_order():
    # Request a page while both directions are active, with a host write
    # and read-ahead in front. Observe the actual data and pointers.
    m = MimicStore()
    m.core.set_by_hand = True
    m.mem[32] = 0xe035
    m.mem[2] = 0xabcd
    m.rx.load(0x80020001)
    m.rx.have, m.rx.word = True, 0xcafe
    m.tx.load(0x80030002)
    m.pg_busy, m.pg_page, m.hold = True, 1, 1
    m.step(bus=("w", 28, 0x1234))
    assert m.mem[0] == 0x1234 and m.refill and not m.pg_have
    m.step()
    assert not m.refill and not m.pg_have and m.mem[1] == 0
    m.step()
    assert m.pg_data == 0xe035 and m.mem[1] == 0 and m.tx.addr == 2
    m.step()
    assert m.mem[1] == 0xcafe and m.tx.addr == 2
    m.step()
    assert m.ahead == 0xcafe and m.tx.addr == 2
    for _ in range(6):
        m.step()
    assert list(m.fifo[0].tx) == [0xabcdabcd]


def test_lookup_order():
    m = MimicStore()
    m.core.set_by_hand = True
    m.rx.load(0xc4000000)
    m.fifo[0].rx.extend([0x04150013, 21])
    m.step()
    assert m.rx.addr == 21 and m.mem[21] == 0
    m.step()
    assert m.mem[21] == 19 and list(m.fifo[0].rx) == [21]
    m.step()
    assert not m.fifo[0].rx
    m.step()
    assert not m.fifo[0].tx
    m.step()
    assert list(m.fifo[0].tx) == [0x00130013]
    assert m.rx.addr == 21 and m.rx.run


def test_write_restart():
    # Rewriting the same register also cancels an in-flight question.
    for phase in ("take", "blocked", "commit"):
        m = MimicStore()
        m.core.set_by_hand = True
        command = 0xc4000000
        m.rx.load(command)
        m.fifo[0].rx.append(0x04150013)
        if phase != "take":
            m.step()
        if phase == "blocked":
            m.refill = True
        m.step(bus=("w", 31, command))
        for _ in range(5):
            m.step()
        assert m.mem[21] == (19 if phase == "commit" else 0)
        assert not m.fifo[0].tx and not m.fifo[0].rx and not m.rx.have


def test_write_contention():
    for cost in (0, 1, 2):
        m = MimicStore()
        m.core.set_by_hand = True
        m.rx.load(0xc4000000)
        m.fifo[0].rx.append(0x04150013)
        m.step()
        if cost == 1:
            m.pg_busy, m.hold = True, 1
        for tick in range(cost):
            m.step(bus=("w", 28, 42) if cost == 2 and tick == 0 else None)
            assert m.mem[21] == 0
        m.step()
        assert m.mem[21] == 19


def test_manchester():
    from test_isa_claims import machine
    from mimic.host import SMConfig

    for instruction, expected in (("nop", 1), ("wait 1 gpio 4", 1), ("set pins, 3", 3),
                                  ("set pindirs, 3", 2), ("nop side 0", 0)):
        c = SMConfig().set_out_pins(0, 2).set_set_pins(0, 2)
        if "side" in instruction:
            c.set_sideset(3, optional=True).set_sideset_pins(0)
        directive = ".side_set 2 opt\n" if "side" in instruction else ""
        m, sm = machine(directive + "out pins, 1\n" + instruction, c)
        m.cod_ctrl = 0x401
        m.pad_oe = 3
        sm.extctrl = 1 << 14
        sm.osr, sm.osr_cnt = 1, 0
        m.step()
        assert m.pads_out == 2
        m.step()
        assert m.pads_out == expected, instruction


def test_crc_send():
    from test_isa_claims import machine
    from mimic.host import SMConfig

    for queued in (False, True):
        c = SMConfig().set_out_pins(0, 1).set_crc().set_set_pins(24, 3)
        c.set_out_shift(True, True, 32)
        m, sm = machine("set pins, 3\nout pins, 1\nin null, 1", c)
        m.crc_ctrl = 6
        m.crc_seed[0] = 0x40000001
        m.step()
        if queued:
            m.fifo[0].tx.append(0x1234)
        m.step()
        assert sm.pc == 2 and m.pads_out == 1 and m.crc_reg == 0x80000002
        assert (sm.osr, sm.osr_cnt) == ((0x1234, 0) if queued else (0, 32))
        assert not m.fifo[0].tx
        m.step()
        assert m.crc_reg == 0x80000002


def test_mrx_retention():
    m = Mimic()
    m.set_by_hand = True
    m.cod_ctrl = 0x420
    m.mrx_valid = 1
    m.mrx_bit = 0
    m.mrx = (0, MRX_DATA, 0, 0, 7, 1)
    m.sync1 = 1
    m.step()
    assert (m.mrx_valid, m.mrx_bit) == (1, 1)
    for _ in range(8):
        m.step()
    assert m.mrx_valid and m.mrx_bit
    m.mrx = (0, MRX_PRE, 0, 0, 7, 1)
    m.sync1 = 1
    m.step()
    assert m.mrx[1] == MRX_DATA and not m.mrx_valid


def test_fraction():
    for measured, periods in ((0, [2, 3, 2, 3]), (64, [2, 2, 3, 2])):
        m = Mimic()
        m.set_by_hand = True
        m.pio_compat = measured
        sm = m.sm[0]
        sm.clkdiv = 0x28000
        for length in periods:
            m.step()
            assert sm.div_cnt == length-1
            for _ in range(length-1):
                m.step()
        m.sync_bypass = 1
        sm.extctrl = 1 << 13
        sm.div_frac = 127
        m.step(1)
        assert sm.div_frac == sm.div_late == sm.div_cnt == 0


def test_debug_fields():
    m = Mimic()
    m.set_by_hand = True
    m.pad_out, m.pad_oe = 0xaa55, 0x81
    m.out_inv, m.oe_inv = 0xffff, 0xff
    assert m.read(7) == 0xaa55 and m.pads_out == 0x55aa
    assert m.read(8) == 0x81 and m.pads_oe == 0x7e
    s = m.sm[3]
    for field, value, bit in (("forced", 1, 27), ("phase", 1, 26), ("exec_valid", 1, 25),
                              ("delay", 31, 16), ("osr_cnt", 32, 8), ("isr_cnt", 32, 0)):
        s.osr_cnt = 0
        setattr(s, field, value)
        assert m._bus_read(0x5d, {}, 0) == value << bit
        setattr(s, field, 0)
    for addr in (16, 20, 21, 22, 23, 97, 98, 0x5e):
        m.write(addr, 0x12345678)
        assert m.read(addr) == 0
    m.write(0x5e, -1)
    assert s.wdt_limit == 0xffffff
    m.write(0x54, 0x80a0)
    m.step()
    assert m.read(2) == 0x08000000
    m.write(0, 0x880)
    assert m.read(0) == 0 and not s.forced and s.osr_cnt == 32


def test_join_at_bus():
    # Only a direct bus master can get these host writes a clock apart.
    m = Mimic()
    m.step(bus=("w", 34, 0x400c0000))
    m.step(bus=("w", 38, 17))
    assert m.read(3) == m.read(2) == 0
    for n in range(8):
        m.write(38, n)
    assert m.read(3) == 8 and m.read(1) & 0x10001 == 0x10001
    m.write(34, 0x400c0000)
    assert m.read(3) == 8


def test_partial_page():
    m = MimicStore()
    b = StoreBus(m)
    b.write(40, 1 << 29)
    b.write(37, (5 << 26) | (27 << 5))
    b.write(36, 0xe01e)
    m.step()
    assert m.pg_page == 30 and m.pg_busy
    b.idle(100)
    b.write(37, (2 << 26) | (27 << 5))
    b.write(36, 0xe001)
    m.step()
    assert m.pg_page == 29 and m.pg_busy


def test_narrow_last_word():
    m = MimicStore()
    b = StoreBus(m)
    b.write(28, 7)
    for i in range(4):
        b.write(38, i)
    b.write(30, 0x80010000)
    m.step()
    assert b.read(30) == 0x10001
    b.write(102, 2)
    assert b.read(102) == 0
    b.write(36, 0x80a0)
    b.idle(3)
    assert list(m.fifo[0].tx) == [1, 2, 3, 0x70007]


def test_watchdog_irq_delay():
    from test_isa_claims import machine
    m, sm = machine("irq wait 0 [31]\nnop\nset y, 1")
    m.pio_compat = 64
    sm.extctrl = 0x40050000
    m.step()
    assert sm.phase and sm.delay == 31
    m.step()
    assert sm.pc == 2 and not sm.phase
    for _ in range(31):
        m.step()
        assert not sm.y
    m.step()
    assert sm.y == 1


@pytest.mark.parametrize("refill", [False, True])
def test_fair_deadlines(refill):
    m = MimicStore()
    b = StoreBus(m)
    b.write(107, 1)
    b.write(16, 0xe000)
    for n in range(4):
        b.write(37+16*n, (5 << 26) | (27 << 5))
        b.write(40+16*n, 1 << 29)
    b.write(0, 15)
    # A pointer write in the request clock leaves one read-ahead.
    m.step(bus=("w", 27, 0) if refill else None)
    assert m.hold == 15
    for n in range(4):
        b.idle(98 + (n == 0 and refill))
        assert m.hold == 15 & ~((1 << n)-1)
        m.step()
        assert m.hold == 15 & ~((2 << n)-1)
    # All queues drained. A fresh pair starts at the lowest.
    b.write(0, 0)
    b.write(0x34, 0xe000)
    m.step()
    b.idle(99)
    assert not m.hold
    b.write(15, 0x900)
    b.write(16, 0xe000)
    b.write(0x24, 0)
    b.write(0x54, 0)
    b.idle(1)
    b.write(0, 9)
    m.step()
    assert m.hold == 9 and m.pg_sm == 0


def test_stream_wrap_and_rate():
    m = MimicStore()
    b = StoreBus(m)
    h = StoreHost(b)
    h.store_write(1022, [1, 2, 3, 4])
    h.stream_tx(3, 1022, 4)
    for t in range(1, 9):
        m.step()
        assert list(m.fifo[3].tx) == [i*0x10001 for i in range(1, t//2+1)]
    assert b.read(30) == 0x30020002
    h.stream_rx(1, 1023, 2)
    for op in (0xe02b, 0xa0c1, 0x8020, 0xe02d, 0xa0c1, 0x8020):
        b.write(0x34, op)
        m.step()
    b.idle(4)
    assert b.read(31) == 0x10010001
    assert h.store_read(1022, 4) == [1, 11, 13, 4]


def test_handoff_word():
    # Two successive pushes, no MOV clock between them. The second PUSH
    # uses the empty ISR as a question for address zero.
    m = MimicStore()
    b = StoreBus(m)
    b.write(27, 9)
    b.write(31, 0xc4000000)
    b.write(38, 0x04000013)
    for op in (0x80a0, 0xa0c7):
        b.write(36, op)
        m.step()
    for op in (0x8020, 0x8020, 0x80a0, 3):
        b.write(16, op)
    b.write(0, 1)
    b.idle(2)
    for _ in range(5):
        assert m.sm[0].pc == 2
        m.step()
    assert m.sm[0].pc == 3 and m.sm[0].osr == 0x00130013


def test_machine_words():
    m = Mimic()
    for i in range(4):
        a = 32 + i*16
        for off, reset, value in ((0, 0x10000, 0x341500), (1, 0x1f000, 0x40003000),
                                  (2, 0xc0000, 0x800c0000), (5, 0x14000000, 0x4010300c),
                                  (8, 0, 0x80001000)):
            assert m.read(a+off) == reset
            m.write(a+off, value)
            assert m.read(a+off) == value
    for a in (20, 21, 22, 23, 97, 98):
        m.write(a, 0xffffffff)
        assert m.read(a) == 0
    m.write(24, 0x404)
    assert m.read(13) & 0x33000000 == 0
    m.write(0x5e, 123)
    assert m.read(0x5e) == 0


def test_log_limit():
    m = Mimic()
    m.set_by_hand = True
    m.sm_enable = 1
    s = m.sm[0]
    s.extctrl = 0x17050000
    s.wdt_cnt = (1 << 23)-1
    m.imem[0][0] = 0x2080
    m.step()
    assert s.wdt_cnt == 1 << 23 and s.pc == 0
    m.step()
    assert s.wdt_cnt == 0 and s.pc == 2
    s.wdt_cnt = 123
    m.imem[0][2] = 0x80a0  # A FIFO stall is not a watchdog wait.
    m.step()
    assert s.wdt_cnt == 0 and s.pc == 2
