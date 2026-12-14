"""The chip as a 1-Wire device with a 64-bit ROM code (a DS2401 serial
number chip, an iButton): host driver for sw/examples/onewire_device.pio.

    dev = OneWireDevice(host, sm, progs, pin, clk_hz, rom_code(0x01, 0x0000123456AB))
    ...
    dev.commands()        # the command bytes masters have sent since the last call

After the constructor the host has nothing to do: resets are answered with
the presence pulse and READ ROM (0x33) with the code, by the two machines
`sm` and `sm + 1`. Wire the pad to the bus; the bus needs its pull-up.

With search=True a third machine also answers SEARCH ROM (0xF0), so
a master can find the device on a wire shared with other devices. The
host still need not participate in any transaction.
"""
from .. import isa
from .. import regs as R
from ..host import SMConfig

READ_ROM, SEARCH_ROM = 0x33, 0xF0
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
    body = bytes([family & 0xFF]) + (serial & 0xFFFFFFFFFFFF).to_bytes(6, "little")
    return body + bytes([crc8(body)])


class OneWireDevice:
    def __init__(self, host, sm, progs, pin, clk_hz, rom, search=False):
        """progs: the two programs of onewire_device.pio by name. rom: eight
        bytes, as rom_code() gives them. clk_hz: 1 MHz or more.
        search=True takes machines sm through sm+2, flags 4..6 and
        the programs from onewire_search.programs()."""
        if search and not 0 <= pin < R.N_OE:
            raise ValueError("SEARCH ROM needs a bidirectional pad")
        if search and not 0 <= sm <= host.n_sm - 3:
            raise ValueError("SEARCH ROM needs three consecutive machines")
        if len(rom) != 8:
            raise ValueError("a ROM code is eight bytes")
        self.host, self.cmd, self.rom_sm, self.rom = host, sm, sm + 1, bytes(rom)
        host.sm_set_pins(sm, 0, 1 << pin)                 # a 0 in the latch: the pad pulls low when it drives
        host.sm_set_pindirs(sm, 0, 1 << pin)

        if search:
            if "rom_search" not in progs:
                from .onewire_search import programs
                progs = dict(progs)
                progs.update(programs())
            p = progs["rom_command"]
        else:
            p = progs["onewire_cmd"]
        host.load_program(p, sm)
        c = SMConfig.for_program(p)
        c.set_in_pins(pin).set_jmp_pin(pin).set_set_pins(pin, 1).set_in_shift(True, False, 32)
        c.set_clkdiv(clk_hz * (1e-6 if search else 2e-6))
        c.set_watchdog(p.public["reset"], 8 if search else 7)     # 256 us low
        host.sm_init(sm, c, initial_pc=p.public["watch"])
        self._load(sm, "osr" if search else "y", READ_ROM << 24)

        p = progs["rom_read" if search else "onewire_rom"]
        host.load_program(p, self.rom_sm)
        c = SMConfig.for_program(p)
        c.set_in_pins(pin).set_out_pins(pin, 1).set_set_pins(pin, 1).set_jmp_pin(pin if search else R.VPIN_IRQ_LSB + GO)
        c.set_out_shift(True, False, 32)
        c.set_clkdiv(clk_hz * 1e-6)                       # a tick of 1 us
        if search:
            c.set_watchdog(p.public["idle"], 8)
        host.sm_init(self.rom_sm, c)
        code = int.from_bytes(self.rom, "little") ^ 0xFFFFFFFFFFFFFFFF      # inverted: a stored 1 pulls low
        self._load(self.rom_sm, "x", code & 0xFFFFFFFF)
        self._load(self.rom_sm, "y", code >> 32)
        if search:
            p = progs["rom_search"]
            host.load_program(p, sm + 2)
            c = SMConfig.for_program(p)
            c.set_in_pins(pin).set_out_pins(pin, 1).set_set_pins(pin, 1).set_jmp_pin(pin)
            c.set_out_shift(True, False, 32).set_clkdiv(clk_hz * 1e-6)
            c.set_mov_status(False, 0).set_status_irq(6)
            c.set_watchdog(p.public["idle"], 8)
            host.sm_init(sm + 2, c)
            self._load(sm + 2, "y", int.from_bytes(self.rom[:4], "little"))
            self._load(sm + 2, "isr", int.from_bytes(self.rom[4:], "little"))
        host.bus.write(R.IRQ, (0b111 if search else 1) << GO)
        host.set_enabled((0b111 if search else 0b11) << sm)

    def _load(self, sm, reg, value):
        """A 32-bit constant through the TX FIFO."""
        self.host.put(sm, value)
        self.host.sm_exec(sm, isa.encode_pull())
        if reg != "osr":
            dst = isa.MOV_DST_NAMES.index(reg)
            self.host.sm_exec(sm, isa.encode_mov(dst, isa.MOV_OP_NONE, isa.SRC_OSR))

    def commands(self):
        """The command bytes that followed a reset, since the last call."""
        out = []
        while not self.host.rx_empty(self.cmd):
            out.append(self.host.get(self.cmd) >> 24)
        return out
