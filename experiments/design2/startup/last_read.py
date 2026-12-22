"""Leave the last store word for read-ahead. Read the verdict elsewhere."""
from mimic import isa, regs as R
from mimic.drivers.ethernet import StoreEthernet
from mimic.program import Program


class ResidueEthernet(StoreEthernet):
    """Requires exclusive use of the CRC until the host reads it."""

    def _good(self):
        return self.host.crc_value() == 0xc704dd7b

    def poll_raw(self):
        if not self.listening:
            return None
        bus = self.host.bus
        bus.idle(1)
        bits = self._received_bits()
        if bits is None:
            return None
        full, tail = divmod(bits, 16)
        # Wait for all full words, an unconditional tail push and the
        # last push. Even after a zero-length tail we have both pushes.
        left, _ = self.host.stream_left(rx=True)
        if self.WORDS - left < full + 2:
            return None
        good = self._good()
        bus.write(R.STREAM_RX, 0)
        self.listening = False

        # Read only the words containing a whole byte. The controller's
        # next fetch now lands on a written word for every frame length.
        words = self.host.store_read(0, full + (tail >= 8))
        odd = bytes([words.pop() >> (16 - tail) & 255]) if tail >= 8 else b""
        raw = b"".join(w.to_bytes(2, "little") for w in words) + odd
        return raw, good and bits % 8 == 0 and 512 <= bits <= self.ROOM


def saved(program):
    """Latch CRC_OK in the otherwise idle output shift register."""
    code = list(program.instructions)
    finish = [isa.encode_push(), isa.encode_in(isa.SRC_PINS, 2),
              isa.encode_push(), isa.encode_set(isa.SET_PINS, 0)]
    if (code[-4:] != finish or program.sideset_size or program.wrap != len(code) - 1
            or program.wrap_target != 0):
        raise ValueError("expected the store receiver with the CRC verdict at the end")
    # IN_BASE selects CRC_OK. MOV sees that pin in bit zero. Leave ISR
    # empty so the following push writes a zero for read-ahead.
    code[-3] = isa.encode_mov(isa.MOVD_OSR, isa.MOV_OP_NONE, isa.SRC_PINS)
    return Program(program.name, code, origin=program.origin, wrap=program.wrap,
                   wrap_target=program.wrap_target, public=program.public, pio_version=program.pio_version)


class SavedEthernet(ResidueEthernet):
    """Same slots and words. The saved verdict survives later CRC use."""

    def __init__(self, host, tx_progs, rx_progs, td, rd, pulse_log2=18):
        program = saved(rx_progs[self.RX_PROGRAM])
        super().__init__(host, tx_progs, {self.RX_PROGRAM: program}, td, rd, pulse_log2)

    def _good(self):
        return bool(self.host.bus.read(R.sm_reg(0, R.SM_DBG_OSR)) & 1)
