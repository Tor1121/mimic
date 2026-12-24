# SPDX-License-Identifier: Apache-2.0
"""Optional SDK-order masked writes for a stopped, idle state machine."""
from operator import index

from mimic import isa, regs as R


def _set(host, sm, values, mask, dirs):
    sm, values, mask = map(index, (sm, values, mask))
    if not 0 <= sm < host.n_sm:
        raise ValueError("invalid state machine")
    width = R.N_OE if dirs else R.N_PADS
    if not 0 <= mask < (1 << width):
        raise ValueError(f"mask outside the {width} available bits")
    if host._enable & (1 << sm):
        raise RuntimeError("stop the machine before changing its mapping")
    pins = R.sm_reg(sm, R.SM_PINCTRL)
    mode = R.sm_reg(sm, R.SM_EXECCTRL)
    saved_pins = host.bus.read(pins)
    saved_mode = host.bus.read(mode)
    if saved_mode >> 31:
        raise RuntimeError("complete or cancel the stalled host instruction first")
    destination = isa.SET_PINDIRS if dirs else isa.SET_PINS
    try:
        # The SDK's atomic alias has no counterpart on this bus. Use
        # the saved word. As with the temporary mapping, keep a single writer.
        host.bus.write(mode, saved_mode & ~(1 << R.EXECCTRL_OUT_STICKY_LSB))
        while mask:
            pin = (mask & -mask).bit_length() - 1
            host.bus.write(pins, (1 << R.PINCTRL_SET_COUNT_LSB) | (pin << R.PINCTRL_SET_BASE_LSB))
            host.sm_exec(sm, isa.encode_set(destination, (values >> pin) & 1))
            mask &= mask - 1
    finally:
        try:
            host.bus.write(pins, saved_pins)
        finally:
            host.bus.write(mode, saved_mode)


def pio_sm_set_pins_with_mask(host, sm, values, mask):
    """One SET per selected level bit, low to high. Use an idle target."""
    _set(host, sm, values, mask, False)


def pio_sm_set_pindirs_with_mask(host, sm, dirs, mask):
    """One SET per selected output enable, low to high. Use an idle target."""
    _set(host, sm, dirs, mask, True)
