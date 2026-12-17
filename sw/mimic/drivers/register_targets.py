"""Small device-side register windows for the frozen chip.

An outside controller supplies all addresses and writes. I2CMemory serves
the windows autonomously. Stay inside the selected registers, or one page
for an EEPROM write. No write protection, busy delay or ticking clock.
"""


def display_block():
    """Synthetic EDID 1.4 base block. One 1600 x 1200 preferred timing."""
    data = bytearray.fromhex(
        "00 ff ff ff ff ff ff 00 04 43 34 12 01 00 00 00"
        "01 24 01 04 a1 2b 20 78 02 9c 68 a0 57 4a 9b 26"
        "12 48 4c 20 00 00")
    data += b"\x01\x01" * 8  # unused standard timings
    data += bytes.fromhex("48 3f 40 30 62 b0 32 40 40 c0 13 00 ab 40 11 00 00 1e")
    data += b"\x00\x00\x00\xfc\x00MIMIC LCD\n   "
    data += (b"\x00\x00\x00\x10" + bytes(14)) * 2
    data += bytes([0, -sum(data) & 255])  # no extensions
    return bytes(data)


def i2c_window(host, device, sda=0):
    """Start a target with address straps low, one store word per byte."""
    from .i2c_memory import I2CMemory
    address = {"DS1307": 0x68, "PCF8563": 0x51, "M24C02": 0x50, "EDID": 0x50,
               "MCP23017": 0x20, "TCA6408A": 0x20}[device]
    image = bytearray(256)
    if device == "EDID":
        image[:128] = display_block()
    elif device == "M24C02":
        image[:] = b"\xff" * 256
    elif device == "TCA6408A":
        image[1] = image[3] = 255
    elif device == "MCP23017":
        image[:2] = b"\xff\xff"
    return I2CMemory(host, sda, address, image)


# One RX event on selection (256), each input octet and deselection
# (512). The host answers each of the first two with OE and a byte.
# The watchdog checks CS even if no further SCK edge arrives.
SPI_PROGRAM = """
.program reply
.wrap_target
idle:
    jmp pin idle
    set x, 1
    mov isr, x
    in null, 8
    push block
byte:
    pull block
    set x, 7
    set y, 0
first:
    wait {launch} pin 1
    out pindirs, 1
bit:
    out pins, 1
resample:
    set y, 1
    wait {sample} pin 1
    in pins, 1
    jmp x-- more
    push block
    jmp byte
more:
    set y, 2
    wait {launch} pin 1
    jmp bit
public check:
    jmp pin drop
    jmp !y first
    jmp y-- which         ; Y=1 resumes sampling, Y=2 launches the next bit
which:
    jmp !y resample
    jmp more
drop:
    set pindirs, 0
    set x, 2
    mov isr, x
    in null, 8
    push block
.wrap
"""


# Register command fields (mask, write prefix, read prefix, address shift).
# One byte per access. ENC28J60 starts in bank zero.
REGISTERS = {
    "ADXL345": (0xc0, 0, 0x80, 0),
    "CC1101": (0xc0, 0, 0x80, 0),
    "nRF24L01+": (0xe0, 0x20, 0, 0),
    "nRF905": (0xf0, 0, 0x10, 0),
    "ENC28J60": (0xe0, 0x40, 0, 0),
    "ST25R3916": (0xc0, 0, 0x40, 0),
    "MRF24J40": (0x81, 1, 0, 1),
}


class SpiWindow:
    """Host-assisted target on MOSI, SCK, select and MISO (pads 0..3).

    Call poll continuously. Allow time for a host round trip after
    selection and each octet, and for watchdog release between frames.
    Use aligned, complete commands. Single target on the bus. The store
    holds the device bytes, one per word, in an initially erased page
    for flash or a zeroed register file. Only the documented transactions
    are modelled, including AVR programming with RESET as select.
    """
    def __init__(self, host, device):
        from ..asm import assemble_one
        from ..host import SMConfig

        self.host, self.device = host, device
        self.packet = bytearray()
        self.enabled = False
        self.loaded = set()
        if device not in REGISTERS and device not in ("W25Q80DV", "AVR ISP"):
            raise ValueError(device)
        if device in REGISTERS:
            host.store_write(0, [0] * 64)
        else:
            host.store_write(0, [255] * 256)
        launch = int(device == "ST25R3916")  # mode 1, sample on falling
        p = assemble_one(SPI_PROGRAM.format(launch=launch, sample=1-launch))
        host.load_program(p, 0)
        c = SMConfig.for_program(p)
        c.set_in_pins(0).set_jmp_pin(2).set_out_pins(3, 1).set_set_pins(3, 1)
        c.set_in_shift(False, False, 32).set_out_shift(False, False, 32)
        c.set_watchdog(p.public["check"], 4)
        host.sm_init(0, c)
        host.set_enabled(1)

    def poll(self):
        if self.host.rx_empty(0):
            return
        event = self.host.get(0)
        if event == 512:
            self._finish()
            return
        if event == 256:
            self.packet.clear()
            # Ready and idle, empty receive pipe on the nRF24.
            reply = {"nRF24L01+": 0x0e, "CC1101": 0x0f, "nRF905": 0,
                     "AVR ISP": 0}.get(self.device)
        else:
            self.packet.append(event)
            reply = self._next()
        self.host.put(0, 0 if reply is None else (256 | reply) << 23)

    def _next(self):
        p = self.packet
        if self.device == "AVR ISP":
            return self._avr()
        if self.device == "W25Q80DV":
            if p[0] == 3 and len(p) >= 4:
                index = int.from_bytes(p[1:4], "big") + len(p) - 4
                if index < 256:
                    return self.host.store_read(index, 1)[0]
        elif len(p) == 1:
            mask, _, read, shift = REGISTERS[self.device]
            if p[0] & mask == read:
                return self.host.store_read((p[0] & ~mask) >> shift, 1)[0]
        return None

    def _finish(self):
        p = self.packet
        if self.device == "W25Q80DV":
            if p == b"\x06":
                self.enabled = True
            elif self.enabled and p[:1] == b"\x02" and 5 <= len(p) <= 260:
                start = int.from_bytes(p[1:4], "big")
                if start >= 256:
                    raise ValueError("only page zero is present")
                for offset, value in enumerate(p[4:]):
                    addr = (start + offset) & 255
                    old, = self.host.store_read(addr, 1)
                    self.host.store_write(addr, [old & value])
                self.enabled = False
        elif self.device == "AVR ISP":
            self.enabled = False
        elif len(p) == 2:
            mask, write, _, shift = REGISTERS[self.device]
            if p[0] & mask == write:
                self.host.store_write((p[0] & ~mask) >> shift, [p[1]])

    def _avr(self):
        # One 64-word flash page, with a separate temporary page in
        # store words 128..255. The shift register echoes the last byte
        # until a read substitutes data on the fourth byte.
        p = self.packet
        echo = p[-1]
        if self.enabled and len(p) == 3 and p[0] in (0x20, 0x28):
            word = p[1] << 8 | p[2]
            if word < 64:
                return self.host.store_read(2 * word + (p[0] >> 3 & 1), 1)[0]
        if len(p) == 4:
            if p[:2] == b"\xac\x53":
                self.enabled = True
            elif self.enabled and p[0] in (0x40, 0x48):
                addr = 2 * (p[2] & 63) + (p[0] >> 3 & 1)
                self.host.store_write(128 + addr, [p[3]])
                self.loaded.add(addr)
            elif self.enabled and p[:3] == b"\x4c\x00\x00":
                for addr in sorted(self.loaded):
                    self.host.store_write(addr, self.host.store_read(128 + addr, 1))
                self.loaded.clear()
            p.clear()
        return echo
