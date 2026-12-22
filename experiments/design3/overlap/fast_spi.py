# SPDX-License-Identifier: Apache-2.0
"""Optional shorter setup for pin simulations on clean digital SPI lines."""
from mimic import regs
from mimic.store import StoreHost


class Streams(StoreHost):
    """Use the port's streaming commands for consecutive data words."""

    def load_program(self, prog, sm=None, offset=0):
        words = list(prog.instructions if hasattr(prog, "instructions") else prog)
        if offset + len(words) > regs.IMEM_WORDS:
            raise ValueError("program does not fit")
        super().load_program([], sm, offset)
        if words:
            self.bus.write_stream(regs.IMEM_DATA, words)
        return offset

    def store_write(self, addr, words, wide=False):
        if wide:
            return super().store_write(addr, words, wide=True)
        self.bus.write(regs.STORE_PTR, addr)
        self.bus.write_stream(regs.STORE_DATA, words)

    def store_read(self, addr, count, wide=False):
        if wide:
            return super().store_read(addr, count, wide=True)
        self.bus.write(regs.STORE_PTR, addr)
        return self.bus.read_stream(regs.STORE_DATA, count)


def accelerate(host):
    """Disable the spike filter before using four clocks per write bit."""
    host.bus.write(regs.SYSCFG, 1 << regs.SYSCFG_HOSTFILT_OFF_LSB)
