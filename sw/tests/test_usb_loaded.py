"""Read back the low-speed demo as the driver loads it into the chip."""

from mimic import isa, regs as R
from mimic.asm import assemble
from mimic.drivers.usb_device import UsbDevice
from util import Bench, EXAMPLES


def test_low_speed_demo_programs():
    source = (EXAMPLES / "usb_device.pio").read_text()
    programs = assemble(source)
    b = Bench(pads=lambda: 1 << 3)  # Idle D− high, D+ low.
    flags = (1 << 3) | (1 << 5)
    b.bus.write(R.IRQ_FORCE, flags)
    UsbDevice(b.host, programs, 2, clk_hz=24e6, addr=0)
    b.host.set_enabled(15, False)
    assert b.bus.read(R.IRQ) & flags == 0
    assert programs == assemble(source)  # Safe to use the same programs again.

    token = list(programs["usb_token"].instructions)
    token[10] = isa.encode_irq(True, False, 3)
    assert b.host.read_program(0, len(token)) == token

    data = programs["usb_data"].instructions
    loaded = b.host.read_program(1, len(data) + 5)
    assert loaded[:-5] == data
    assert loaded[-2:] == [isa.encode_irq(False, False, flag) for flag in (5, 3)]
    for sm, last in ((0, 10), (1, len(loaded) - 1)):
        ctrl = b.bus.read(R.sm_reg(sm, R.SM_EXECCTRL))
        assert (ctrl >> R.EXECCTRL_WRAP_TOP_LSB) & 31 == last
