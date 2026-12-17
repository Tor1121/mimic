"""Non-blind second attempt. Answer mixed LPC memory and I/O cycles."""
from pathlib import Path

from mimic.asm import assemble
from mimic.host import SMConfig

SOURCE = Path(__file__).with_name("target.pio").read_text()


class Target:
    """Exclusive target. Queue a byte before each read and drain after each cycle."""

    def __init__(self, host, source=SOURCE):
        self.host = host
        programs = assemble(source)
        for sm, name in enumerate(("address", "reply")):
            prog = programs[name]
            host.load_program(prog, sm)
            c = SMConfig.for_program(prog)
            c.set_in_pins(0).set_in_shift(False, False, 32)
            c.set_jmp_pin(2 if sm == 0 else 1)
            if sm == 1:
                c.set_out_pins(0, 4).set_set_pins(0, 4).set_out_shift(True, False, 8)
            host.sm_init(sm, c, initial_pc=prog.wrap_target)
        host.sm_set_pins(1, 0, 15)
        host.sm_set_pindirs(1, 0, 15)
        host.enable_in_sync(3)

    def queue(self, byte):
        self.host.put(1, byte & 255)

    def cycle(self):
        address = self.host.get_blocking(0)
        word = self.host.get_blocking(1)
        # The read type alone fits in four bits. Every write has DIR set
        # and carries another eight bits in low-nibble-first order.
        if word > 15:
            kind = "mem_write" if word & 0x400 else "io_write"
            return kind, address, (word & 15) << 4 | (word >> 4 & 15)
        return ("mem_read" if word & 4 else "io_read"), address, None
