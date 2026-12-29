"""Open findings. Run explicitly. Failures are the evidence, never xfailed."""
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


@pytest.mark.parametrize("word", [0x40a1, 0x8101, 0xa0f9])
def test_text(word):
    line = isa.disassemble(word)
    assert asm.assemble_one(".program p\n" + line).instructions == [word]


@pytest.mark.parametrize("directive", [".pio_version nonsense", ".origin 31"])
def test_directive(directive):
    with pytest.raises(asm.AsmError):
        asm.assemble_one(".program p\n" + directive + "\nnop\nnop")


@pytest.mark.parametrize("fn,args", [
    (isa.encode_set, (0, 32)), (isa.encode_jmp, (0, -1)),
    (isa.encode_wait, (2, 0, 1)), (isa.encode_in, (0, 33)),
    (isa.encode_out, (0, -1)), (isa.encode_mov, (0, 4, 0)),
    (isa.encode_irq, (False, False, 32)),
    (dali.address_byte, (64, 0)), (wiegand.card26, (256, 0)),
    (lin.pid, (64,)), (onewire_device.rom_code, (1, 1 << 48)),
    (ps2.frame, (256,)), (usb_device.token_word, ("IN", 128)),
])
def test_fields(fn, args):
    with pytest.raises(ValueError):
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
    ("store_write", (1024, [1])), ("store_write", (0, [65536])),
    ("store_read", (0, -1)), ("page_load", (0, 32)), ("page_load", (4, 0)),
    ("stream_tx", (0, 0, 1024)), ("stream_rx", (0, 0, 1024)), ("look_up", (4,)),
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


@pytest.mark.parametrize("name,payload", [("ACK", b""), ("DATA0", bytes(9))])
def test_usb(name, payload):
    dev = usb_device.UsbDevice(Sim().host, programs("usb_device"), 0)
    with pytest.raises(ValueError):
        dev.queue(name, payload)


@pytest.mark.parametrize("cls,file,prog,setup,method,args", [
    (DmxTx, "dmx_tx", "dmx_tx", (0,), "send", ([256],)),
    (ModbusTx, "modbus", "modbus_tx", (0, 1), "send", (b"",)),
    (HdlcTx, "hdlc", "hdlc_tx", (0, 1), "send", (b"",)),
    (PulseTx, "pulse_pair", "pulse_pair", (0,), "pulse", (1, 10)),
    (MidiOut, "uart_tx", "uart_tx", (0, 40e6), "note_on", (128,)),
    (Rc5Tx, "rc5", "rc5_tx", (0, 40e6), "send", (32, 0)),
])
def test_driver(cls, file, prog, setup, method, args):
    driver = cls(Sim().host, 0, programs(file)[prog], *setup)
    with pytest.raises(ValueError):
        getattr(driver, method)(*args)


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
    assert request(1, 0) == [isa.encode_set(isa.SET_X, 0)]


@pytest.mark.parametrize("address,sms", [(128, (0, 1, 2)), (80, (0, 0, 1))])
def test_target(address, sms):
    from mimic.drivers.i2c_target import I2CTarget

    s = Sim()
    with pytest.raises(ValueError):
        I2CTarget(s.host, programs("i2c_target"), 0, address, sms)
    assert not s.out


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
