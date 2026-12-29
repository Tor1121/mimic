"""Public host calls. Replay reads and pad outputs with verif/replay."""
import pytest

from mimic import isa, regs as R
from mimic.host import SMConfig
from mimic.sim import Sim


@pytest.mark.parametrize("spi", [False, True])
def test_clear_after_refused_bank_switch(spi):
    h = Sim(spi=spi).host
    h.store_banks(rx=1)
    h.look_up(3)
    assert h.store_banks() == 4  # RX still owns the upper bank
    h.clear()
    assert h.bus.read(R.STORE_BANK) == 0


def test_clear_during_page_queue():
    sim = Sim()
    h = sim.host
    h.store_banks(host=1, pages=1)
    h.store_write(0, [isa.NOP] * 32)
    for sm in range(4):
        h.page_load(sm, 0)
    h.clear()
    assert h.page_busy() == 0
    assert h.bus.read(R.STORE_BANK) == 0
    h.load_program([0xffff] * 32, 3)
    sim.run(500)
    assert h.read_program(3, 32) == [0xffff] * 32


@pytest.mark.parametrize("sm", [0, 3])
def test_driver_lookup_does_not_consume_next_program(sm):
    from mimic.drivers.i2c_memory import I2CMemory

    sim = Sim()
    h = sim.host
    I2CMemory(h, 2, 0x50)
    sim.run(40)
    h.clear()
    h.load_program([isa.encode_set(isa.SET_X, 17),
                    isa.encode_mov(isa.MOVD_ISR, 0, isa.SRC_X),
                    isa.encode_push(), isa.encode_jmp(0, 3)], sm)
    h.sm_init(sm, SMConfig())
    h.set_enabled(1 << sm)
    sim.run(20)
    assert h.rx_level(sm) == 1
    assert h.get(sm) == 17
    assert h.tx_empty(sm)
    assert not h.bus.read(R.STREAM_RX) >> 31


@pytest.mark.parametrize("method,args", [
    ("load_program", ([0], [0, 0])), ("load_program", ([0], [])),
    ("load_program", ([0], 4)), ("load_program", ([0], 0, -1)),
    ("load_program", ([0, 65536], 1)), ("load_program", ([-1], 1)),
    ("load_program", ([0] * 33, 2)), ("read_program", (1, 2, 31)),
    ("read_program", (0, -1)), ("read_program", (4, 1)),
    ("sm_exec", (0, 65536)), ("sm_init", (1, SMConfig(), 32)),
])
def test_program_bounds_before_bus(method, args):
    sim = Sim()
    with pytest.raises(ValueError):
        getattr(sim.host, method)(*args)
    assert not sim.out


def test_full_instruction_memories():
    h = Sim().host
    words = [0] + [isa.NOP] * 30 + [65535]
    h.load_program(words)
    h.load_program([123], (0, 3), 31)
    for sm in range(4):
        assert h.read_program(sm, 32) == words[:31] + [123 if sm in (0, 3) else 65535]


@pytest.mark.parametrize("method,args", [
    ("put", (4, 1)), ("get", (4,)), ("tx_level", (4,)), ("rx_level", (4,)),
    ("sm_set_config", (4, SMConfig())), ("sm_clear_fifos", (-1,)),
    ("sm_exec_stalled", (4,)), ("tx_full", (4,)), ("rx_empty", (4,)),
    ("tx_empty", (-1,)), ("sm_set_pins", (4, 1, 1)),
    ("set_enabled", (16,)), ("enable_in_sync", (16,)),
    ("sm_restart", (16,)), ("clkdiv_restart", (-1,)),
])
def test_machine_selection_before_bus(method, args):
    sim = Sim()
    with pytest.raises(ValueError, match="machine"):
        getattr(sim.host, method)(*args)
    assert not sim.out


def test_spi_stream_remembers_generator_width():
    s = Sim(spi=True)
    ext = SMConfig().set_host_width(8).extctrl
    s.bus.write_stream(R.sm_reg(3, R.SM_EXTCTRL), iter([0, ext]))
    s.host.put(3, 0x5a)
    assert s.host.tx_level(3) == 1  # one byte, not four separate FIFO entries


def test_spi_stream_checks_four_lines_before_transfer():
    from mimic.spi import SpiBus

    sent = []
    bus = SpiBus(lambda tx: sent.append(tx) or bytes(len(tx)))
    with pytest.raises(ValueError):
        bus.write_stream(R.SYSCFG, iter([1 << R.SYSCFG_HOSTNIB_W_LSB, 0]))
    assert not sent


@pytest.mark.parametrize("mask", [-1, 1 << 32])
def test_pin_mask_before_iteration(mask, monkeypatch):
    s = Sim()
    # Trap before the loop. An arithmetic right shift never clears a negative mask.
    monkeypatch.setattr(s.bus, "read", lambda addr: pytest.fail("unexpected pin access"))
    with pytest.raises(ValueError, match="pin mask"):
        s.host.sm_set_pins(0, 0, mask)


def test_spi_clear_after_direct_lookup():
    s = Sim(spi=True)
    s.bus.write(R.STREAM_RX, (1 << 31) | (1 << R.STREAM_LOOK_LSB))
    s.host.clear()
    assert not s.bus.read(R.STREAM_RX) >> 31


@pytest.mark.parametrize("method,args", [
    ("read", (128,)), ("read_stream", (128, 1)),
    ("write", (128, 1)), ("write_stream", (128, [1])),
])
def test_spi_address(method, args):
    s = Sim(spi=True)
    s.host.set_enabled(1)
    with pytest.raises(ValueError):
        getattr(s.bus, method)(*args)
    assert s.bus.read(R.CTRL) == 1


@pytest.mark.parametrize("reply", [0xffffffff, 0xf])
def test_clear_disconnected_or_busy_page_register(monkeypatch, reply):
    s = Sim()
    s.host.page_load(0, 0)
    s.run(150)
    read = s.bus.read
    polls = []

    def page_read(addr):
        if addr == R.PAGE_LOAD:
            polls.append(addr)
            return reply
        return read(addr)

    monkeypatch.setattr(s.bus, "read", page_read)
    if reply == 0xf:
        with pytest.raises(TimeoutError, match="page load"):
            s.host.clear()
        assert len(polls) == 64
    else:
        s.host.clear()
        assert len(polls) == 1


def test_clear_unused_store_keeps_original_timing(monkeypatch):
    s = Sim()
    step = s.bus._step
    extra = []

    def capture(bus):
        if bus and bus[1] in (R.PAGE_LOAD, R.STREAM_TX, R.STREAM_RX):
            extra.append(bus)
        return step(bus)

    monkeypatch.setattr(s.bus, "_step", capture)
    s.host.clear()
    assert extra == []
