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
