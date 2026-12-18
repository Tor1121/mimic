"""Digital command subsets for the December 17 follow-up. Pad order for
the SPI device is input, clock, select, output (SDIO uses pad 0 both ways).
The host services each header while the outside clock pauses. The machine
then shifts one byte or word without host assistance.
"""
from ..asm import assemble_one
from ..host import SMConfig
from .wire_trials import start

# The reply descriptor contains count (zero for WREN), OE and up to
# sixteen wire-order data bits. Push the received payload at deselection.
SERIAL = """
.program serial
    wait {active} pin 2
    set x, 7
cmd:
    wait {launch} pin 1
    wait {sample} pin 1
    in pins, 1
    jmp x-- cmd
    push
    pull
    out x, 5
    jmp !x finish
    out pindirs, 1
bit:
    {before}
    out pins, 1
    {after}
    wait {sample} pin 1
    in pins, 1
    jmp x-- bit
finish:
    wait {idle} pin 2
    set pindirs, 0
    push
"""


class SerialRegister:
    def __init__(self, host, name, fifo=b""):
        self.host, self.name = host, name
        self.header = None
        self.enabled = False
        self.cursor = 0
        self.length = len(fifo)
        host.store_write(0, [0]*32)
        if fifo:
            host.store_write(32, fifo)
        high = int(name == "X2444")
        launch = int(name == "ADE7758")
        wait = f"wait {launch} pin 1"
        p = assemble_one(SERIAL.format(active=high, idle=1-high, launch=launch, sample=1-launch,
                                         before="" if high else wait, after=wait if high else ""))
        host.load_program(p, 0)
        out = 0 if name == "ADNS-5020" else 3
        c = SMConfig.for_program(p)
        c.set_in_pins(0).set_out_pins(out, 1).set_set_pins(out, 1)
        c.set_in_shift(False, False, 32).set_out_shift(False, False, 32)
        host.sm_init(0, c)
        host.set_enabled(1)

    def poll(self):
        if self.host.rx_empty(0):
            return
        value = self.host.get(0)
        if self.header is not None:
            cmd = self.header
            if self.name == "X2444":
                if cmd & 0x87 == 0x84:
                    self.enabled = True
                elif self.enabled and cmd & 0x87 == 0x83:
                    self.host.store_write((cmd >> 3) & 15, [value])
            elif self.name == "RFM12":
                if cmd == 0xb0:
                    self.cursor += 1
            elif cmd & 128:
                self.host.store_write(cmd & 127, [value])
            self.header = None
            return
        self.header = value
        size, data = 8, None
        if self.name == "X2444":
            if value & 0x87 == 0x84:
                self.host.put(0, 0)
                return
            size = 16
            if value & 0x86 == 0x86:
                data, = self.host.store_read((value >> 3) & 15, 1)
        elif self.name == "RFM12":
            if value == 0xb0 and self.cursor < self.length:
                data, = self.host.store_read(32+self.cursor, 1)
        elif not value & 128:
            data, = self.host.store_read(value, 1)
        word = (size-1) << 27
        if data is not None:
            word |= 1 << 26 | data << (26-size)
        self.host.put(0, word)


def ad5626(host, code):
    """Mode 3. Data, clock, CS and LDAC on pads 0 to 3."""
    if not 0 <= code < 4096:
        raise ValueError("12 bits required")
    start(host, """
.program dac
    pull
    set x, 11
    set pins, 5 [3]
loop:
    set pins, 4
    out pins, 1 [3]
    set pins, 5 [3]
    jmp x-- loop
    set pins, 7 [3]
    set pins, 3 [3]
    set pins, 7
""", width=4, control=1, outputs=15, levels=14, words=[code << 20])


def adf4351(writer, integer, fraction):
    """Single R0 update on an initialized synthesizer, modulus already set."""
    if not 75 <= integer <= 65535 or not 0 <= fraction < 4095:
        raise ValueError("invalid divider")
    writer.write((integer << 15 | fraction << 3).to_bytes(4, "big"))


def ltc2607(master, channel, code):
    """CA pins grounded, write and update one DAC."""
    if channel not in (0, 1):
        raise ValueError("expected A or B")
    if master.write_blocking(0x10, bytes([0x30 | channel]) + code.to_bytes(2, "big")):
        raise OSError("missing ACK")


def packet_crc(data):
    """ATSHA204A CRC16, low bit first on input, low byte first on output."""
    crc = 0
    for byte in data:
        for bit in range(8):
            feedback = (crc >> 15) ^ (byte >> bit & 1)
            crc = (crc << 1 & 0xffff) ^ (0x8005 if feedback else 0)
    return crc.to_bytes(2, "little")


class ReportTarget:
    """An initialized Nunchuk or an awake ATSHA204A with synthetic data.
    Service the host between requests and as the answer FIFO drains.
    """
    def __init__(self, host, programs, name, data):
        from .i2c_target import I2CTarget
        self.host, self.name = host, name
        self.request, self.pending = bytearray(), bytearray()
        address, size = {"ATSHA204A": (0x60, 4), "Nunchuk": (0x52, 6)}[name]
        if len(data) != size:
            raise ValueError("wrong report size")
        host.store_write(0, data)
        self.target = I2CTarget(host, programs, 0, address)

    def poll(self):
        t = self.target
        self.request += t.received()
        if t.stopped() and self.request:
            p = self.request
            if self.name == "Nunchuk" and p == b"\0":
                self.pending.extend(self.host.store_read(0, 6))
            if (self.name == "ATSHA204A" and p[:6] == bytes([3, 7, 48, 0, 0, 0])
                    and p[6:] == packet_crc(p[1:6])):
                report = bytes([7] + self.host.store_read(0, 4))
                self.pending.extend(report + packet_crc(report))
            self.request.clear()
        if self.pending and not self.host.tx_full(t.answer):
            t.queue([self.pending.pop(0)])


def nes_pad(host, pressed):
    """Latch and clock on pads 1 and 2. Button mask bit 7 = A, bit 0 = right."""
    host.store_write(0, [pressed])
    buttons, = host.store_read(0, 1)
    start(host, """
.program pad
    pull
    wait 1 pin 0
    set x, 7
    wait 0 pin 0
bit:
    out pins, 1
    wait 0 pin 1
    wait 1 pin 1
    jmp x-- bit
    set pins, 1
""", input_pin=1, levels=1, words=[(255 ^ buttons) << 24])
