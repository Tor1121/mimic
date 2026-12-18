"""Restricted SPI device profiles. MOSI, SCLK, /CS, MISO on pads 0..3.
The external clock leaves time for poll() on the host register bus.
"""
from .reserve_serial import machine

# One or two command bytes. A descriptor selects whether the next byte
# is driven by the chip or written by the outside controller.
REGISTER = """
.program reg
    wait 0 pin 2
    set x, {last}
header:
    wait {launch} pin 1
    wait {sample} pin 1
    in pins, 1
    jmp x-- header
    push
    pull
    set x, 7
    out pindirs, 1
payload:
    wait {launch} pin 1
    out pins, 1
    wait {sample} pin 1
    in pins, 1
    jmp x-- payload
    wait 1 pin 2
    set pindirs, 0
    push
"""

# The touch controller shifts a null bit, a twelve-bit result and
# three trailing zeros. Drive DOUT throughout selection.
TOUCH = """
.program touch
    wait 0 pin 2
    set pins, 0
    set pindirs, 1
    set x, 7
command:
    wait 1 pin 1
    in pins, 1
    wait 0 pin 1
    jmp x-- command
    push
    pull
    set x, 14
    wait 1 pin 1
sample:
    wait 0 pin 1
    out pins, 1
    wait 1 pin 1
    jmp x-- sample
    wait 1 pin 2
    set pindirs, 0
"""

# The ADC shifts a prepared conversion while receiving the control word.
# Load the next word before selection, first bit valid before the sample.
CONVERSION = """
.program conversion
    pull
    wait 0 pin 2
    out pins, 1
    set pindirs, 1
    set x, {last}
bit:
    wait {edge} pin 1
    in pins, 1
    wait {other} pin 1
    out pins, 1
    jmp x-- bit
    wait {edge} pin 1
    in pins, 1
    wait 1 pin 2
    set pindirs, 0
    push
"""


class Peripheral:
    def __init__(self, host, name):
        self.host, self.name, self.command = host, name, None
        if name == "ADS7846":
            host.store_write(5, [0xa53])  # synthetic X
            source = TOUCH
        elif name == "AD7908":
            host.store_write(0, [0x32, 0x59, 0xf8, 0xc3, 0x0a, 0x77, 0x6b, 0x42])
            source = CONVERSION.format(last=14, edge=0, other=1)
        elif name == "LTC2422 diagnostic":
            # Related LTC2422 channel-zero format only. Diagnostic, no
            # claim that the unavailable LTC2420 sheet specifies this.
            host.store_write(0, [0x296ca8], wide=True)
            source = CONVERSION.format(last=22, edge=1, other=0)
        else:
            falling = int(name == "ADS1299")
            source = REGISTER.format(last=15 if falling else 7, launch=falling, sample=1-falling)
            reg, reset = {"MFRC522": (11, 8), "LIS3DH": (32, 7),
                          "LSM6DSL": (16, 0), "ADS1299": (5, 0x61)}[name]
            host.store_write(reg, [reset])
        machine(host, 0, source, out=3)
        if name == "AD7908":
            self._conversion(0)
        elif name == "LTC2422 diagnostic":
            host.put(0, host.store_read(0, 1, wide=True)[0] << 8)
        host.set_enabled(1)

    def _conversion(self, channel):
        code, = self.host.store_read(channel, 1)
        self.host.put(0, channel << 28 | code << 20)

    def poll(self):
        if self.host.rx_empty(0):
            return
        word = self.host.get(0)
        if self.name == "AD7908":
            if word & 0x8000:
                self._conversion((word >> 10) & 7)
        elif self.name == "ADS7846":
            code, = self.host.store_read((word >> 4) & 7, 1)
            self.host.put(0, code << 20)
        elif self.name == "LTC2422 diagnostic":
            return
        elif self.command is None:
            if self.name == "ADS1299":
                if word & 255 or word >> 13 not in (1, 2):
                    raise ValueError("single-register WREG/RREG only")
                read, reg = word >> 13 == 1, word >> 8 & 31
            else:
                read = bool(word & 128)
                reg = {"LIS3DH": word & 63, "MFRC522": word >> 1 & 63,
                       "LSM6DSL": word & 127}[self.name]
            self.command = read, reg
            self.host.put(0, 1 << 31 | self.host.store_read(reg, 1)[0] << 23 if read else 0)
        else:
            read, reg = self.command
            if not read:
                self.host.store_write(reg, [word & (63 if self.name == "MFRC522" else 255)])
            self.command = None


def update_dac(host, channel, value):
    """DAC8562 write and update with LDAC strapped low. DIN, SCLK, SYNC."""
    from ..asm import assemble_one
    from ..host import SMConfig
    if channel not in (0, 1) or not 0 <= value <= 65535:
        raise ValueError("select A or B and a 16-bit code")
    p = assemble_one("""
.program update
    pull
    set pins, 0 [3]
    set x, 23
bit:
    out pins, 1
    set pins, 1 [3]
    set pins, 0 [3]
    jmp x-- bit
    set pins, 2
""")
    host.load_program(p, 0)
    c = SMConfig.for_program(p)
    c.set_set_pins(1, 2).set_out_pins(0, 1).set_out_shift(False, False, 32)
    host.sm_init(0, c)
    host.sm_set_pins(0, 4, 7)
    host.sm_set_pindirs(0, 7, 7)
    host.put(0, (0x18 | channel) << 24 | value << 8)
    host.set_enabled(1)
