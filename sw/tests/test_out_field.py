"""A one-bit-at-a-time reference for outgoing levels and directions."""
import random

import pytest

from mimic import isa, regs as R
from mimic.host import SMConfig
from mimic.sim import Sim


@pytest.mark.parametrize("right", [False, True])
@pytest.mark.parametrize("dirs", [False, True])
def test_departing_bits_at_every_base_and_width(right, dirs):
    sim = Sim()
    host = sim.host
    dest = isa.OUT_PINDIRS if dirs else isa.OUT_PINS
    n = R.N_OE if dirs else R.N_PADS
    host.sm_init(0, SMConfig().set_out_shift(right, False, 32))
    state = 0
    rng = random.Random(171)
    for base in range(32):
        for width in range(1, 33):
            # The mask width can be zero, shorter or longer than the field.
            for count in (width, (width * 7 + base) % 33):
                data = rng.getrandbits(32)
                mapping = SMConfig().set_out_pins(base, count)
                host.bus.write(R.sm_reg(0, R.SM_PINCTRL), mapping.pinctrl)
                host.put(0, data)
                host.sm_exec(0, isa.encode_pull())
                host.sm_exec(0, isa.encode_out(dest, width))
                sim.run(2)
                for i in range(count):
                    pin = (base + i) % 32
                    if pin < n:
                        bit = (data >> (i if right else 32 - width + i)) & 1 if i < width else 0
                        state = (state & ~(1 << pin)) | (bit << pin)
                observed = sim.model.pads_oe if dirs else sim.model.pads_out
                assert observed == state, (base, width, count, hex(data))
