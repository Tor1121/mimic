"""The chip as a 1-Wire device with a 64-bit ROM code (a DS2401 serial
number chip, an iButton): host driver for sw/examples/onewire_device.pio.

    dev = OneWireDevice(host, sm, progs, pin, clk_hz, rom_code(0x01, 0x0000123456AB))
    ...
    dev.commands()        # the command bytes masters have sent since the last call

After the constructor the host has nothing to do: resets are answered with
the presence pulse and READ ROM (0x33) with the code, by the two machines
`sm` and `sm + 1`. Wire the pad to the bus; the bus needs its pull-up.

What it does not do: SEARCH ROM (0xF0), by which a master finds devices
whose codes it does not know. It is one device with one code, read by a
master that asks for it.
"""
from .. import isa
from .. import regs as R
from ..host import SMConfig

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
    body = bytes([family & 0xFF]) + (serial & 0xFFFFFFFFFFFF).to_bytes(6, "little")
    return body + bytes([crc8(body)])


class OneWireDevice:
    def __init__(self, host, sm, progs, pin, clk_hz, rom):
        """progs: the two programs of onewire_device.pio by name. rom: eight
        bytes, as rom_code() gives them. clk_hz: 1 MHz or more."""
        if len(rom) != 8:
            raise ValueError("a ROM code is eight bytes")
        self.host, self.cmd, self.rom_sm, self.rom = host, sm, sm + 1, bytes(rom)
        host.sm_set_pins(sm, 0, 1 << pin)                 # a 0 in the latch: the pad pulls low when it drives
        host.sm_set_pindirs(sm, 0, 1 << pin)

        p = progs["onewire_cmd"]
        host.load_program(p, sm)
        c = SMConfig.for_program(p)
        c.set_in_pins(pin).set_jmp_pin(pin).set_set_pins(pin, 1).set_in_shift(True, False, 32)
        c.set_clkdiv(clk_hz * 2e-6)                       # a tick of 2 us
        c.set_watchdog(p.public["reset"], 7)              # 128 ticks: 256 us of low is a reset
        host.sm_init(sm, c, initial_pc=p.public["watch"])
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
        host.bus.write(R.IRQ, 1 << GO)
        host.set_enabled(0b11 << sm)

    def _load(self, sm, reg, value):
        """A 32-bit constant into X or Y, through the TX FIFO."""
        self.host.put(sm, value)
        self.host.sm_exec(sm, isa.encode(isa.OP_PUSHPULL, 0xA0, 0))                  # pull
        self.host.sm_exec(sm, isa.encode(isa.OP_MOV, ({"x": 1, "y": 2}[reg] << 5) | 7, 0))   # mov x/y, osr

    def commands(self):
        """The command bytes that followed a reset, since the last call."""
        out = []
        while not self.host.rx_empty(self.cmd):
            out.append(self.host.get(self.cmd) >> 24)
        return out
