"""The chip as a 1-Wire device with a 64-bit ROM code (a DS2401 serial
number chip, an iButton): host driver for sw/examples/onewire_device.pio.

    dev = OneWireDevice(host, sm, progs, pin, clk_hz, rom_code(0x01, 0x0000123456AB))
    ...
    dev.commands()        # the command bytes masters have sent since the last call

After the constructor the host has nothing to do: resets are answered with
the presence pulse and READ ROM (0x33) with the code, by the two machines
`sm` and `sm + 1`. Wire the pad to the bus; the bus needs its pull-up.

For SEARCH ROM as well, pass the merged programs of onewire_device.pio
and onewire_search.pio. The latter adds a third machine and IRQ 5.
Alternatively, search=True loads three 1 us programs including the
READ ROM path. The host can supply the optional program table from
onewire_search.programs() or assemble it on demand.
"""
from .. import isa
from .. import regs as R
from ..host import SMConfig, _check

READ_ROM = 0x33
GO = 4                                       # the IRQ flag between the two machines


def crc8(data):
    """The 1-Wire CRC: x^8 + x^5 + x^4 + 1, least significant bit first."""
    crc = 0
    for byte in data:
        for _ in range(8):
            mix = (crc ^ byte) & 1
            crc >>= 1
            if mix:
                crc ^= 0x8C
            byte >>= 1
    return crc


def rom_code(family, serial):
    """The eight bytes of a ROM code as they go over the wire: the family
    code (0x01 for a serial-number chip), six bytes of serial number with
    the lowest first, and the CRC of those seven."""
    _check(family, 255, "ROM family")
    _check(serial, 0xFFFFFFFFFFFF, "ROM serial")
    body = bytes([family]) + serial.to_bytes(6, "little")
    return body + bytes([crc8(body)])


class OneWireDevice:
    def __init__(self, host, sm, progs, pin, clk_hz, rom, search=False, fast_recovery=False, alarm=False):
        """progs: the two programs of onewire_device.pio by name. rom: eight
        bytes, as rom_code() gives them. clk_hz: 1 MHz or more.

        With fast_recovery=True supply onewire_discovery.pio. The two
        machines use one-microsecond ticks. Add search=True for the
        third machine and set_alarm(). For a board merge the programs
        from onewire_search.programs() into the table on the host."""
        if alarm and not search:
            raise ValueError("alarm participation needs search=True")
        if (fast_recovery or alarm) and "rom_discovery" not in progs:
            raise ValueError("include onewire_discovery.pio")
        if fast_recovery and not 0 <= sm <= host.n_sm - 2:
            raise ValueError("READ ROM needs two consecutive machines")
        if (search or fast_recovery) and not 0 <= pin < R.N_OE:
            raise ValueError("1-Wire needs a bidirectional pad")
        if search and not 0 <= sm <= host.n_sm - 3:
            raise ValueError("SEARCH ROM needs three consecutive machines")
        if len(rom) != 8:
            raise ValueError("a ROM code is eight bytes")
        self.host, self.cmd, self.rom_sm, self.rom = host, sm, sm + 1, bytes(rom)
        host.sm_set_pins(sm, 0, 1 << pin)                 # a 0 in the latch: the pad pulls low when it drives
        host.sm_set_pindirs(sm, 0, 1 << pin)

        if search or fast_recovery:
            from .onewire_search import configure
            configure(self, host, sm, progs, pin, clk_hz, search, alarm)
            return

        search = "onewire_search" in progs
        p = progs["search_cmd" if search else "onewire_cmd"]
        host.load_program(p, sm)
        c = SMConfig.for_program(p)
        c.set_in_pins(pin).set_jmp_pin(pin).set_set_pins(pin, 1).set_in_shift(not search, False, 32)
        c.set_clkdiv(clk_hz * 2e-6)                       # a tick of 2 us
        c.set_watchdog(p.public["reset"], 7)              # 128 ticks: 256 us of low is a reset
        host.sm_init(sm, c, initial_pc=p.public["watch"])
        if search:
            host.put(sm, 0xCC)                          # bit-reversed READ ROM
            host.sm_exec(sm, isa.encode_pull())
        else:
            self._load(sm, "y", READ_ROM << 24)

        p = progs["onewire_rom"]
        host.load_program(p, self.rom_sm)
        c = SMConfig.for_program(p)
        c.set_in_pins(pin).set_out_pins(pin, 1).set_set_pins(pin, 1).set_jmp_pin(R.VPIN_IRQ_LSB + GO)
        c.set_out_shift(True, False, 32)
        c.set_clkdiv(clk_hz * 1e-6)                       # a tick of 1 us
        host.sm_init(self.rom_sm, c)
        code = int.from_bytes(self.rom, "little") ^ 0xFFFFFFFFFFFFFFFF      # inverted: a stored 1 pulls low
        self._load(self.rom_sm, "x", code & 0xFFFFFFFF)
        self._load(self.rom_sm, "y", code >> 32)
        if search:
            p = progs["onewire_search"]
            host.load_program(p, sm + 2)
            c = SMConfig.for_program(p)
            c.set_in_pins(pin).set_set_pins(pin, 1).set_jmp_pin(pin)
            c.set_clkdiv(clk_hz * 1e-6).set_out_shift(True, False, 32)
            c.set_watchdog(p.public["idle"], 8)
            host.sm_init(sm + 2, c, initial_pc=p.public["idle"])
            raw = int.from_bytes(self.rom, "little")
            self._load(sm + 2, "y", raw & 0xFFFFFFFF)
            self._load(sm + 2, "isr", raw >> 32)
        host.bus.write(R.IRQ, (3 if search else 1) << GO)
        host.set_enabled((7 if search else 3) << sm)

    def set_alarm(self, active):
        """Change participation in EC between transactions, while idle.
        Requires search=True and the discovery command program.
        """
        if not hasattr(self, "_alarm"):
            raise ValueError("enable search with the discovery program")
        pc, launch = self._alarm
        self.host.load_program([launch if active else isa.NOP], self.cmd, offset=pc)

    def _load(self, sm, reg, value):
        """A 32-bit constant into a register, through the TX FIFO."""
        self.host.put(sm, value)
        self.host.sm_exec(sm, isa.encode(isa.OP_PUSHPULL, 0xA0, 0))                  # pull
        self.host.sm_exec(sm, isa.encode(isa.OP_MOV, ({"x": 1, "y": 2, "isr": 6}[reg] << 5) | 7, 0))   # mov x/y, osr

    def commands(self):
        """The command bytes that followed a reset, since the last call."""
        out = []
        while not self.host.rx_empty(self.cmd):
            out.append(self.host.get(self.cmd) >> 24)
        return out
