"""Receive-only experiments. Keep the pad synchronizers enabled."""
from copy import deepcopy

from mimic import isa, regs
from mimic.host import Host
from mimic.drivers.usb_device import _full_speed_programs
from traffic import programs


class Registered(Host):
    """Dedicate PIN_MATCH to the lower USB input before enabling the machines."""

    def __init__(self, bus, base, full):
        super().__init__(bus)
        self.full = full
        self.pin_match({base: 1})

    def sm_init(self, sm, cfg, initial_pc=0):
        if sm in (0, 1, 2):
            # IN sees the previous first wire on 26, current pair-active
            # on 27. A one-clock false SE0 on a falling first wire now
            # still sees its previous high, preserving NRZI history.
            cfg.set_in_pins(regs.VPIN_MATCH)
            if sm == 2 and not self.full:
                # A virtual input has no pad OE. EDGESYNC would follow
                # our own transmitted edges. Use the existing four-tick
                # IN responder at a quarter of the low-speed core clock.
                cfg.set_edgesync(False).set_clkdiv_int_frac(4)
            if self.full and sm == 0:
                cfg.set_wrap(0, 22)
            if self.full and sm == 1:
                cfg.set_jmp_pin(regs.VPIN_LINE)
        super().sm_init(sm, cfg, initial_pc)

    def load_program(self, prog, sm=None, offset=0):
        if sm == 2:
            prog = _full_speed_programs(programs("usb_device"))["usb_in"]
            assert prog.wrap_target == 22 and prog.wrap == 31
            # As in SM0, compensate for the register. Sample the pair
            # near the middle of a bit, once per four ticks.
            prog.instructions[22:26] = [
                isa.encode_wait(1, isa.WAIT_PIN, 0),
                isa.encode_in(isa.SRC_PINS, 1, 2),
                isa.encode_jmp(isa.JMP_PIN, 23),
                isa.encode_jmp(isa.JMP_ALWAYS, 27),
            ]
        if self.full and sm in (0, 1):
            prog = deepcopy(prog)
            w = prog.instructions
            if sm == 0:
                assert len(w) == 22 and prog.wrap == 21 and w[0] == 0x21a0
                w[0] = isa.encode_wait(1, isa.WAIT_PIN, 0)  # compensate for the register
                # Check twice before ending the token. Both routes back
                # to IN still take four clocks, including the IN itself.
                w[2:5] = [isa.encode_jmp(isa.JMP_PIN, 23, 1),
                          isa.encode_jmp(isa.JMP_PIN, 1),
                          isa.encode_irq(False, False, 4)]
                w.insert(20, isa.encode_jmp(isa.JMP_PIN, 19))
                prog.wrap = 22
                w.append(isa.encode_jmp(isa.JMP_ALWAYS, 1))
            else:
                assert len(w) == 32 and prog.wrap == 23 and w[21] == 0x00d3
                # Require two consecutive low samples to leave the skip
                # loop. Trade adaptive sampling for a fixed four clocks.
                w[1:4] = [isa.encode_jmp(isa.JMP_PIN, 1)] * 2 + [w[2]]
                # Begin data one clock earlier. With the delayed first pin
                # the old sampling point can coincide with a one-cycle
                # false SE0 when the upper pad changes first.
                assert w[16] == isa.encode_in(isa.SRC_PINS, 1, 1)
                w[16] = isa.encode_in(isa.SRC_PINS, 1)
                w[21] = isa.encode_jmp(isa.JMP_ALWAYS, 23, 1)
        super().load_program(prog, sm, offset)
