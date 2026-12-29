"""Library boundary and reuse regressions from the pre-freeze review."""
from pathlib import Path

import pytest

from mimic import asm, isa, regs as R
from mimic.drivers import dali, lin, onewire_device, ps2, usb_device, wiegand
from mimic.drivers.dmx import DmxTx
from mimic.drivers.hdlc import HdlcTx
from mimic.drivers.i2c import I2C48
from mimic.drivers.midi import MidiOut
from mimic.drivers.modbus import ModbusTx
from mimic.drivers.pulse_pair import PulseTx
from mimic.drivers.rc5 import Rc5Tx
from mimic.host import SMConfig
from mimic.sim import Sim


def programs(name):
    return asm.assemble((Path(__file__).resolve().parents[2] / "sw/examples" / (name + ".pio")).read_text())


def test_wiegand_two_full_words():
    s = Sim()
    s.bus.write(R.SYSCFG, 1)
    p = programs("wiegand")
    reader = wiegand.WiegandReader(s.host, 0, p["wiegand_tx"], 0, 1e6, tick_us=5)
    door = wiegand.WiegandController(s.host, 1, p["wiegand_rx"], 0, 1e6, bits=32, tick_us=1)
    reader.send([1, 0] * 16)
    reader.send([0] * 32)
    s.run(14000)
    assert door.read() == [[1, 0] * 16, [0] * 32]
    # Within each card the pulses start every 40 ticks. The two
    # instructions between cards add two ticks to that interval.
    low = [v & 3 != 3 for v in s.out]
    starts = [i for i in range(1, len(low)) if low[i] and not low[i-1]]
    assert len(starts) == 64
    assert [b-a for a, b in zip(starts, starts[1:])] == [200]*31 + [210] + [200]*31
    assert all(low[i:i+11] == [True]*10 + [False] for i in starts)


@pytest.mark.parametrize("word", [0x40a1, 0x8101, 0xa0f9])
def test_text(word):
    line = isa.disassemble(word)
    assert asm.assemble_one(".program p\n" + line).instructions == [word]


def test_exact_text():
    assert isa.disassemble(0x40a1) == "in status, 1"
    for word in (0x8101, 0xa0f9, 0x2048, 0x2064, 0xc060, 0xc008, 0x4080, 0xe160):
        assert isa.disassemble(word) == f".word 0x{word:04x}"
    assert isa.disassemble(0x0800, 2, True) == ".word 0x0800"


@pytest.mark.parametrize("directive", [".pio_version nonsense", ".origin 31"])
def test_directive(directive):
    with pytest.raises(asm.AsmError):
        asm.assemble_one(".program p\n" + directive + "\nnop\nnop")


def test_directive_limits():
    for token, version in (("0", 0), ("1", 1), ("rp2040", 0), ("rp2350", 1)):
        p = asm.assemble_one(f".pio_version {token}\n.program p\n.origin 31\nnop")
        assert p.pio_version == version and p.origin == 31
    for token in ("2", "1.0", "unknown"):
        with pytest.raises(asm.AsmError, match="pio_version"):
            asm.assemble_one(f".pio_version {token}\n.program p\nnop")


@pytest.mark.parametrize("fn,args", [
    (isa.encode_set, (0, 32)), (isa.encode_jmp, (0, -1)),
    (isa.encode_wait, (2, 0, 1)), (isa.encode_in, (0, 33)),
    (isa.encode_out, (0, -1)), (isa.encode_mov, (0, 4, 0)),
    (isa.encode_irq, (False, False, 32)),
])
def test_encoder(fn, args):
    with pytest.raises(ValueError):
        fn(*args)


@pytest.mark.parametrize("fn,args", [
    (isa.encode_push, (2,)), (isa.encode_pull, (False, 2)),
    (isa.encode_irq, (0, 2, 0)), (isa.encode_mov, (8, 0, 0)),
    (isa.encode_in, (0, 0)), (isa.encode_out, (8, 1)),
    (isa.encode_jmp, (8, 0)), (isa.encode_wait, (1, 4, 0)),
    (isa.encode_set, (0, 3.5)), (isa.encode_peek, (32,)),
])
def test_encoder_neighbors(fn, args):
    with pytest.raises(ValueError, match="integer in"):
        fn(*args)


@pytest.mark.parametrize("method,args", [
    ("set_in_shift", (True, True, 33)), ("set_out_shift", (False, True, -1)),
    ("set_clkdiv", (0.9999,)), ("set_clkdiv", (65536.0001,)),
    ("set_watchdog", (0, 24)), ("set_fifo_join", ("typo",)), ("set_host_width", (24,)),
])
def test_config(method, args):
    with pytest.raises(ValueError):
        getattr(SMConfig(), method)(*args)


@pytest.mark.parametrize("method,args", [
    ("crc_config", (2, 8, 7)), ("crc_config", (0, 8, 257)),
    ("crc_config", (0, 8, 7, 256)), ("crc_value", (0,)),
    ("coder_config", (True, 8)), ("coder_config", (True, 0, 0, 16)),
    ("pin_match", ({0: 2},)),
])
def test_host(method, args):
    s = Sim()
    with pytest.raises(ValueError):
        getattr(s.host, method)(*args)
    assert not s.out


@pytest.mark.parametrize("method,args", [
    ("store_write", (1024, [1])), ("store_write", (0, [65536])),
    ("store_read", (0, -1)), ("page_load", (0, 32)), ("page_load", (4, 0)),
    ("stream_tx", (0, 0, 1024)), ("stream_rx", (0, 0, 1024)), ("look_up", (4,)),
])
def test_store(method, args):
    s = Sim()
    with pytest.raises(ValueError):
        getattr(s.host, method)(*args)
    assert not s.out


def test_store_preflight():
    from mimic.program import Program

    s = Sim()
    h = s.host
    for call in (lambda: h.store_write(0, iter([1, -1])),
                 lambda: h.store_write(0, [1 << 32], wide=True),
                 lambda: h.store_page(0, Program("big", [0]*33)),
                 lambda: h.look_up(0, bytes=True, writes=True),
                 lambda: h.stream_tx(4, 0, 1), lambda: h.stream_rx(1, -1, 1)):
        with pytest.raises(ValueError):
            call()
        assert not s.out


@pytest.mark.parametrize("method,args", [
    ("write_blocking", (128, b"")), ("write_blocking", (1, [256])),
    ("read_blocking", (1, -1)), ("write_read_blocking", (1, b"a", -1)),
])
def test_i2c(method, args, monkeypatch):
    s = Sim()
    master = I2C48(s.host, 0, programs("i2c_48"), 0)
    # Bound even an infinite loop by trapping the first access.
    for op in ("read", "write"):
        monkeypatch.setattr(s.bus, op, lambda *a: pytest.fail(f"unexpected bus access {a}"))
    with pytest.raises(ValueError):
        getattr(master, method)(*args)


@pytest.mark.parametrize("address,sms", [(128, (0, 1, 2)), (80, (0, 0, 1))])
def test_target(address, sms):
    from mimic.drivers.i2c_target import I2CTarget

    s = Sim()
    with pytest.raises(ValueError):
        I2CTarget(s.host, programs("i2c_target"), 0, address, sms)
    assert not s.out


@pytest.mark.parametrize("name,payload", [("ACK", b""), ("DATA0", bytes(9))])
def test_usb(name, payload):
    s = Sim()
    dev = usb_device.UsbDevice(s.host, programs("usb_device"), 0)
    before = len(s.out)
    with pytest.raises(ValueError, match="DATA0|eight bytes"):
        dev.queue(name, payload)
    assert len(s.out) == before


def test_usb_fields():
    with pytest.raises(ValueError, match="address"):
        usb_device.token_word("IN", 128)
    with pytest.raises(ValueError, match="endpoint"):
        usb_device.token_word("OUT", 0, 16)
    s = Sim()
    with pytest.raises(ValueError, match="address"):
        usb_device.UsbDevice(s.host, programs("usb_device"), 0, addr=-1)
    assert not s.out
    dev = usb_device.UsbDevice(s.host, programs("usb_device"), 0)
    before = len(s.out)
    for method in (dev.set_rx_address, dev.set_tx_address, dev.set_address):
        with pytest.raises(ValueError, match="address"):
            method(128)
    with pytest.raises(ValueError, match="address"):
        dev.queue("DATA1", then_addr=-1)
    assert len(s.out) == before


@pytest.mark.parametrize("fn,args", [
    (dali.address_byte, (64, 0)), (wiegand.card26, (256, 0)),
    (lin.pid, (64,)), (onewire_device.rom_code, (1, 1 << 48)),
    (ps2.frame, (256,)),
])
def test_fields(fn, args):
    with pytest.raises(ValueError):
        fn(*args)


@pytest.mark.parametrize("cls,file,prog,setup,method,args", [
    (DmxTx, "dmx_tx", "dmx_tx", (0,), "send", ([256],)),
    (ModbusTx, "modbus", "modbus_tx", (0, 1), "send", (b"",)),
    (HdlcTx, "hdlc", "hdlc_tx", (0, 1), "send", (b"",)),
    (PulseTx, "pulse_pair", "pulse_pair", (0,), "pulse", (1, 10)),
    (MidiOut, "uart_tx", "uart_tx", (0, 40e6), "note_on", (128,)),
    (Rc5Tx, "rc5", "rc5_tx", (0, 40e6), "send", (32, 0)),
])
def test_driver(cls, file, prog, setup, method, args):
    s = Sim()
    driver = cls(s.host, 0, programs(file)[prog], *setup)
    before = len(s.out)
    with pytest.raises(ValueError, match="must be"):
        getattr(driver, method)(*args)
    assert len(s.out) == before


def test_read_program_preserves_fifo():
    s = Sim()
    h = s.host
    h.load_program([isa.NOP], 1)
    h.sm_init(1, SMConfig().set_out_shift(True, True, 32))
    s.run(2)
    h.put(1, 42)
    assert h.tx_level(1) == 1
    assert h.read_program(1, 1) == [isa.NOP]
    assert h.tx_level(1) == 1


def test_read_program_preserves_outputs():
    s = Sim()
    h = s.host
    h.load_program([isa.NOP], 1)
    h.sm_init(1, SMConfig().set_sideset_pins(2).set_sideset(1))
    h.sm_set_pins(1, 4, 4)
    assert h.bus.read(R.DBG_PADOUT) == 4
    assert h.read_program(1, 1) == [isa.NOP]
    assert h.bus.read(R.DBG_PADOUT) == 4


@pytest.mark.parametrize("spi", [False, True])
@pytest.mark.parametrize("dirs", [False, True])
def test_read_program_state(spi, dirs):
    s = Sim(spi=spi)
    h, sm = s.host, 3
    words = [isa.NOP, isa.encode_set(isa.SET_X, 23)]
    h.load_program(words, sm, offset=30)
    cfg = SMConfig().set_sideset_pins(2).set_sideset(1, pindirs=dirs)
    cfg.set_out_shift(True, True, 32)
    h.sm_init(sm, cfg)
    h.sm_exec(sm, isa.encode_set(isa.SET_X, 13))
    h.sm_exec(sm, isa.encode_in(isa.SRC_X, 5))
    h.sm_exec(sm, isa.encode_push())
    h.sm_exec(sm, isa.encode_in(isa.SRC_X, 4))
    h.sm_exec(sm, isa.encode_mov(isa.MOVD_OSR, 0, isa.SRC_X))
    h.sm_exec(sm, isa.encode_out(isa.OUT_NULL, 32))
    h.sm_set_pins(sm, 4, 4)
    h.sm_set_pindirs(sm, 4, 4)
    h.put(sm, 0x12345678)
    h.put(sm, 0xabcdef01)

    def snapshot():
        local = (R.SM_CLKDIV, R.SM_EXECCTRL, R.SM_SHIFTCTRL, R.SM_PINCTRL,
                 R.SM_EXTCTRL, R.SM_DBG_ISR, R.SM_DBG_OSR, R.SM_DBG_STATE)
        return [h.bus.read(R.sm_reg(sm, reg)) for reg in local] + [
            h.bus.read(reg) for reg in (R.FLEVEL, R.DBG_PADOUT, R.DBG_PADOE)]

    before = snapshot()
    assert before[5] and before[-2:] == [4, 4]
    assert (h.tx_level(sm), h.rx_level(sm)) == (2, 1)
    assert h.read_program(sm, 2, 30) == words
    assert snapshot() == before
    assert h.bus.read(R.sm_reg(sm, R.SM_ADDR)) & 31 == 31
    assert h.get(sm) == 13 << 27
    for value in (0x12345678, 0xabcdef01):
        h.sm_exec(sm, isa.encode_pull())
        s.run(2)
        assert h.bus.read(R.sm_reg(sm, R.SM_DBG_OSR)) == value
        # Repeat with a nonempty OSR as well as the empty-OSR case above.
        loaded = snapshot()
        assert h.read_program(sm, 1, 30) == words[:1]
        assert snapshot() == loaded
        h.sm_exec(sm, isa.encode_out(isa.OUT_NULL, 32))


def test_partial_page_after_clear():
    s = Sim()
    h = s.host
    for page in (0, 16):
        h.store_write(page * 32, [isa.encode_set(isa.SET_X, page)] + [0] * 31)

    def request(count, value):
        cfg = SMConfig().set_set_pins(27, count)
        cfg.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
        h.sm_init(0, cfg)
        h.sm_exec(0, isa.encode_set(isa.SET_PINS, value))
        s.run(150)
        return h.read_program(0, 1)

    assert request(5, 16) == [isa.encode_set(isa.SET_X, 16)]
    h.clear()
    # A partial request keeps the previous high bits, even across clear.
    assert request(1, 0) == [isa.encode_set(isa.SET_X, 16)]
    h.clear()
    assert request(5, 0) == [isa.encode_set(isa.SET_X, 0)]


@pytest.mark.parametrize("method,args", [
    ("pin_match", ({1.5: 1},)), ("pin_match", ({}, 2)),
    ("crc_route", (0.5,)), ("crc_value", (32, 2)),
    ("page_fair", (2,)), ("manchester_rx_clock", (48,)),
])
def test_selector_types(method, args):
    s = Sim()
    with pytest.raises(ValueError, match="must be"):
        if method == "manchester_rx_clock":
            s.host.manchester_rx_clock(*args, follow=2)
        else:
            getattr(s.host, method)(*args)
    assert not s.out


def test_no_truncation_in_config():
    with pytest.raises(ValueError, match="0..1"):
        SMConfig().set_out_shift(True, 1.5, 32)


@pytest.mark.parametrize("optional", [False, True])
def test_read_program_ordinary_sequence(optional, monkeypatch):
    s = Sim()
    h = s.host
    h.load_program([isa.NOP], 2)
    h.sm_init(2, SMConfig().set_sideset(1 if optional else 0, optional))
    transfers = []
    read, write = s.bus.read, s.bus.write

    def record_read(reg):
        transfers.append(("r", reg))
        return read(reg)

    def record_write(reg, value):
        transfers.append(("w", reg, value))
        write(reg, value)

    monkeypatch.setattr(s.bus, "read", record_read)
    monkeypatch.setattr(s.bus, "write", record_write)
    assert h.read_program(2, 0) == []
    assert h.read_program(2, 1) == [isa.NOP]
    assert transfers == [("w", R.sm_reg(2, R.SM_INSTR), 0),
                         ("r", R.sm_reg(2, R.SM_ADDR)),
                         ("r", R.sm_reg(2, R.SM_INSTR))]
