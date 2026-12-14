"""Single-drop BQ2022A SDQ. Use a pulled-up bidirectional pad per endpoint."""

from mimic import regs
from mimic.host import SMConfig


def crc8(data):
    """Figure 7-13, shift right for LSB-first, reflected 0x31."""
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0x8C if crc & 1 else 0)
    return crc


def _configure(host, sm, prog, pin, clk_hz):
    if not 0 <= pin < 8:
        raise ValueError("SDQ requires a bidirectional pad")
    host.set_enabled(1 << sm, False)
    host.load_program(prog, sm)
    host.sm_set_pindirs(sm, 0, 1 << pin)
    host.sm_set_pins(sm, 0, 1 << pin)
    c = SMConfig.for_program(prog)
    c.set_clkdiv(clk_hz / 1_000_000)
    c.set_in_pins(pin).set_set_pins(pin, 1).set_out_pins(pin, 1).set_jmp_pin(pin)
    return c.set_in_shift(True, False, 32).set_out_shift(True, False, 32)


class Controller:
    """Each request clocks a byte or a reset and returns sampled bus levels."""

    def __init__(self, host, programs, pin=0, sm=0, clk_hz=40_000_000):
        self.host, self.sm = host, sm
        c = _configure(host, sm, programs["sdq_host"], pin, clk_hz)
        host.sm_init(sm, c)
        host.set_enabled(1 << sm)

    def _exchange(self, word):
        self.host.put_blocking(self.sm, word)
        # Leave bus cycles for store transfers even on the direct model bus.
        for _ in range(1000):
            self.host.bus.idle(128)
            if not self.host.rx_empty(self.sm):
                return self.host.get(self.sm) >> 24
        raise TimeoutError("SDQ transfer stalled")

    def reset(self):
        if self._exchange(0) & 0x80:
            raise OSError("no SDQ presence")

    def write(self, data):
        for b in bytes(data):
            if self._exchange((b << 1) | 1) != b:
                raise OSError("SDQ write echo mismatch")

    def read(self, count=1):
        return bytes(self._exchange(0x1FF) for _ in range(count))

    def _verify(self, data):
        if self.read()[0] != crc8(data):
            self.reset()
            raise OSError("SDQ CRC mismatch")

    def rom(self):
        self.reset()
        self.write(b"\x33")
        identity = self.read(7)
        self._verify(identity)
        return identity

    def profile(self):
        self.reset()
        self.write(b"\xcc\x99")
        return self.read()[0]

    def stage_memory(self, start, data):
        """Check an eight-byte write through buffer CRC, then abort by reset."""
        data = bytes(data)
        if len(data) != 8 or not 0 <= start < 128 or start % 8:
            raise ValueError("need an aligned eight-byte block")
        self.reset()
        header = bytes((0x0F, start, 0))
        self.write(b"\xcc" + header)
        self._verify(header)
        self.write(data)
        self._verify(data)
        self.reset()

    def stage_status(self, start, value):
        """Check a status write through CRC, then abort by reset."""
        if not 0 <= start < 7:
            raise ValueError("expected a programmable status byte")
        packet = bytes((0x55, start, 0, value))
        self.reset()
        self.write(b"\xcc" + packet)
        self._verify(packet)
        self.reset()

    def _addressed(self, command, start, end, block):
        if not 0 <= start < end:
            raise ValueError("address out of range")
        self.reset()
        header = bytes((command, start, 0))
        self.write(b"\xcc" + header)
        self._verify(header)
        data = bytearray()
        while start < end:
            part = self.read(block - start % block)
            self._verify(part)
            data.extend(part)
            start += len(part)
        return bytes(data)

    def memory(self, start=0, page_crc=False):
        """Read through 007Fh, checking the header and each requested CRC."""
        if page_crc:
            return self._addressed(0xC3, start, 128, 32)
        return self._addressed(0xF0, start, 128, 128)

    def status(self, start=0):
        return self._addressed(0xAA, start, 8, 8)


def load_device(host, programs, memory, serial, status=b"\xff" * 7 + b"\0",
                pin=1, sm=1, clk_hz=40_000_000):
    """Enable a device with volatile write buffer. Reserves the store and CRC unit."""
    memory, serial, status = bytes(memory), bytes(serial), bytes(status)
    if (len(memory), len(serial), len(status)) != (128, 6, 8) or status[-1]:
        raise ValueError("need 128 EPROM, 6 serial and 8 status bytes (last 00)")
    cmd = programs["sdq_command"]
    c = _configure(host, sm, cmd, pin, clk_hz)
    c.set_set_pins(27, 5).set_sideset_pins(24).set_crc()
    c.set_watchdog(cmd.public["restart"], 8)
    c.extctrl |= 1 << regs.EXTCTRL_PAGES_LSB
    host.sm_init(sm, c, initial_pc=cmd.public["idle"])
    host.crc_config(0, 8, 0x31)

    # A table for each command level. The low five bits select the
    # handler. The rest specify a data index or an address bank.
    pc = cmd.public
    dispatch = [pc["idle"]] * 512
    dispatch[0x33] = pc["direct"] | (639 << 5)
    dispatch[0xCC] = pc["skip_rom"]
    dispatch[256 + 0x99] = pc["direct"] | (632 << 5)
    for bank, op in enumerate((0xF0, 0xC3, 0xAA, 0x0F, 0x55)):
        dispatch[256 + op] = pc["addressed"] | (bank << 5)
    host.store_write(0, dispatch)
    for name in ("command", "address", "reply", "select", "check", "buffer"):
        host.store_page(pc[name + "_page"], programs["sdq_" + name])

    # Each data byte has a continuation PC above it. Y counts down.
    # Two views of the same EPROM differ only at the page boundaries.
    reply = programs["sdq_reply"].public

    def install(top, data, pages=False, final="last_crc"):
        words = []
        for i, b in enumerate(data, 1):
            action = "more"
            if i == len(data):
                action = final
            elif pages and i % 32 == 0:
                action = "boundary"
            words.append(b | (reply[action] << 8))
        host.store_write(top + 1 - len(words), reversed(words))

    install(1023, memory)
    install(895, memory, pages=True)
    install(767, status)
    install(639, b"\x09" + serial)
    install(632, b"\x55", final="finished")
    host.look_up(sm, writes=True)
    host.set_enabled(1 << sm)
