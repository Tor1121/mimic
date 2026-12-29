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
