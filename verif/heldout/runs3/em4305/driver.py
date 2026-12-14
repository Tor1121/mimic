"""EM4205/4305 digital interface, data sheet v4.0, pp. 8-13."""
from mimic.host import SMConfig
from mimic import regs as R


def data_field(word):
    """Table 12, LSB first. The last (45th) bit is zero."""
    if word is None or not 0 <= word < 1 << 32:
        raise ValueError("expected an unsigned 32-bit word")
    field = columns = 0
    for row in range(4):
        byte = (word >> (8 * row)) & 255
        columns ^= byte
        field |= (byte | (byte.bit_count() % 2 << 8)) << (9 * row)
    return field | (columns << 36)


def command(name, address=None, word=None):
    """Pack the sync zero, command with parity, and arguments (Fig. 12)."""
    # Strings are in transmission order, including command parity.
    codes = {"write": "0101", "read": "1001", "login": "0011",
             "protect": "1100", "disable": "1010"}
    bits = int(codes[name][::-1], 2) << 1
    size = 5
    if name in ("write", "read"):
        if address is None or not 0 <= address < 16:
            raise ValueError("expected a four-bit address")
        bits |= (address | (address.bit_count() % 2 << 6)) << size
        size += 7
    elif address is not None:
        raise ValueError("unexpected address")
    if name in ("disable", "read") and word is not None:
        raise ValueError("unexpected data")
    if name != "read":
        bits |= data_field(0xffffffff if name == "disable" else word) << size
        size += 45
    return size, bits


class Reader:
    """One command at a time. Allow the tag to finish before sending again."""

    def __init__(self, host, prog, pin=12, sm=0, clk_hz=40_000_000, field_hz=125_000):
        if not 100_000 <= field_hz <= 150_000:
            raise ValueError("field must be in the 100-150 kHz range")
        self.host, self.sm = host, sm
        cfg = SMConfig.for_program(prog)
        cfg.set_sideset_pins(pin).set_jmp_pin(16).set_out_shift(True, False, 32)
        cfg.set_clkdiv(clk_hz / (2 * field_hz))
        host.load_program(prog, sm)
        host.sm_init(sm, cfg)
        host.sm_set_pins(sm, 0, 1 << pin)
        host.sm_set_pindirs(sm, 1 << pin, 1 << pin)
        host.bus.write(R.IRQ, 1)
        host.set_enabled(1 << sm)

    def send(self, name, address=None, word=None):
        size, bits = command(name, address, word)
        packet = (bits << 6) | (size - 1)
        self.host.put(self.sm, packet & 0xffffffff)
        if size > 26:
            self.host.put(self.sm, packet >> 32)
        self.host.bus.write(R.IRQ_FORCE, 1)


class ReadWordRx:
    """Receive a successful RF/32 Manchester reply on a quiet RTF link."""

    def __init__(self, host, prog, pin, sm=2, clk_hz=40_000_000):
        self.host, self.sm = host, sm
        cfg = SMConfig.for_program(prog)
        cfg.set_in_pins(pin).set_in_shift(True, True, 32)
        cfg.set_clkdiv(clk_hz / 125_000)
        host.load_program(prog, sm)
        host.sm_init(sm, cfg)
        host.set_enabled(1 << sm)

    def read(self, timeout=1_000_000):
        """Check the preamble, parity and stop bit before returning the word."""
        low = self.host.get_blocking(self.sm, timeout)
        high = self.host.get_blocking(self.sm, timeout) >> 11
        reply = ~(low | (high << 32)) & ((1 << 53) - 1)
        field = reply >> 8
        word = sum(((field >> (9 * i)) & 255) << (8 * i) for i in range(4))
        if (reply & 255) != 0x50 or data_field(word) != field:
            raise ValueError("invalid Read Word reply")
        return word


class Tag:
    """Reader-talk-first, one preloaded Read Word reply, nominal 125 kHz."""

    def __init__(self, host, prog, carrier, load, address, word, sm=1, clk_hz=40_000_000):
        _, request = command("read", address)
        reply = (data_field(word) << 8) | 0x50  # preamble 00001010 in air order
        packet = (reply << 6) | 52
        cfg = SMConfig.for_program(prog)
        cfg.set_in_pins(carrier).set_in_shift(True, False, 32)
        cfg.set_out_pins(load, 1).set_set_pins(load, 1).set_out_shift(True, False, 32)
        cfg.set_watchdog(prog.public["stopped"], 7)
        cfg.set_clkdiv(clk_hz / 500_000)
        host.load_program(prog, sm)
        host.sm_init(sm, cfg)
        host.sm_set_pins(sm, 0, 1 << load)
        host.sm_set_pindirs(sm, 1 << load, 1 << load)
        host.put(sm, request << 20)
        host.put(sm, packet & 0xffffffff)
        host.put(sm, packet >> 32)
        host.set_enabled(1 << sm)
