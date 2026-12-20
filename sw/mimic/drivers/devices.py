"""Small, blocking operations for already powered, ready devices.

Use I2CMaster (address straps low) or SPIWriter (mode 0 except as noted).
The host supplies the fields. The bus program supplies the edges. No
power-up sequencing, write-cycle polling or radio operation is implied.
"""


def _write(bus, address, data):
    if bus.write_blocking(address, bytes(data)):
        raise OSError("I2C write failed")


def _bcd(value):
    return (value // 10 << 4) | (value % 10)


def set_ds1307(bus, year, month, day, weekday, hour, minute, second):
    """Supply a valid calendar date in 2000..2099, Sunday = 1."""
    fields = second, minute, hour, weekday, day, month, year - 2000
    if any(not low <= x <= high for x, low, high in
           zip(fields, (0, 0, 0, 1, 1, 1, 0), (59, 59, 23, 7, 31, 12, 99))):
        raise ValueError("invalid time field")
    _write(bus, 0x68, [0] + [_bcd(x) for x in fields])


def queue_lm75a(target, half_degrees):
    """Queue a temperature-register response on an I2CTarget at 0x48."""
    if not -110 <= half_degrees <= 250:
        raise ValueError("temperature outside -55..125 C")
    target.queue(bytes([(half_degrees >> 1) & 255, (half_degrees & 1) << 7]))


def write_m24c02(bus, offset, data):
    data = bytes(data)
    if not 0 <= offset < 256 or not 1 <= len(data) <= 16 - offset % 16:
        raise ValueError("expected data within one 16-byte page")
    _write(bus, 0x50, bytes([offset]) + data)


def set_pca9571(bus, outputs):
    _write(bus, 0x25, [outputs])


def set_tca6408a(bus, outputs, inputs):
    """Load the latch before switching pins to outputs. A one keeps an input."""
    _write(bus, 0x20, [1, outputs])
    _write(bus, 0x20, [3, inputs])


def set_mcp23017(bus, outputs, inputs):
    """BANK=0 and sequential mode. Low eight bits on port A."""
    for reg, word in ((0x14, outputs), (0, inputs)):
        _write(bus, 0x20, [reg, word & 255, word >> 8])


def show_max7219(bus, digits, intensity):
    """One MAX7219 with Code B digits, least significant first."""
    if not 1 <= len(digits) <= 8 or not 0 <= intensity <= 15:
        raise ValueError("bad digit count or intensity")
    if any(not 0 <= x <= 9 for x in digits):
        raise ValueError("decimal digits only")
    bus.write([9, (1 << len(digits)) - 1])
    bus.write([10, intensity])
    bus.write([11, len(digits) - 1])
    for register, digit in enumerate(digits, 1):
        bus.write([register, digit])
    bus.write([12, 1])  # normal operation


def measure_adxl345(bus, range_g):
    """Mode 3, full resolution, four-wire SPI. Start in standby."""
    bus.write([0x31, 8 | (2, 4, 8, 16).index(range_g)])
    bus.write([0x2d, 8])


def sync_cc1101(bus, sync_word, length):
    """IDLE with SO already low on selection. Burst from SYNC1 to PKTLEN."""
    bus.write([0x40 | 4, sync_word >> 8, sync_word & 255, length])


def configure_nrf24l01(bus, channel, delay_us, retries):
    """Power down or standby with CE low."""
    if not (0 <= channel <= 125 and 0 <= retries <= 15
            and 250 <= delay_us <= 4000 and delay_us % 250 == 0):
        raise ValueError("bad channel or retransmit parameters")
    bus.write([0x25, channel])
    bus.write([0x24, (delay_us // 250 - 1) << 4 | retries])


def load_nrf905(bus, address, payload):
    """Standby, default four-byte address width. Address in SPI byte order."""
    if len(address) != 4 or not 1 <= len(payload) <= 32:
        raise ValueError("bad address or payload length")
    bus.write([4, len(payload)])  # TX_PW
    bus.write(b"\x22" + bytes(address))
    bus.write(b"\x20" + bytes(payload))


def buffer_enc28j60(bus, offset, data):
    """RX and TX inactive, AUTOINC set. Set EWRPT in bank zero."""
    if not data or not 0 <= offset <= 8192 - len(data):
        raise ValueError("outside buffer")
    bus.write([0xbf, 3])  # clear both bank selectors in ECON1
    bus.write([0x42, offset & 255])
    bus.write([0x43, offset >> 8])
    bus.write(b"\x7a" + bytes(data))


def load_st25r3916(bus, data):
    """Mode 1, empty FIFO."""
    if not 1 <= len(data) <= 512:
        raise ValueError("expected 1..512 FIFO bytes")
    bus.write(b"\x80" + bytes(data))


def program_w25q80dv(bus, offset, data):
    """One erased, unprotected page. Wait for BUSY to clear before reuse."""
    if not 0 <= offset < 1 << 20 or not 1 <= len(data) <= 256 - offset % 256:
        raise ValueError("expected data within one flash page")
    packet = bytes([2, offset >> 16, offset >> 8 & 255, offset & 255]) + bytes(data)
    bus.write([6])
    bus.write(packet)


def show_ws2801(bus, pixels):
    """RGB triples. Keep SCK low for >500 us before and after the call.
    Supply data fast enough to avoid that gap inside the string.
    """
    data = bytearray()
    for red, green, blue in pixels:
        data.extend((red, green, blue))
    bus.write(data)
