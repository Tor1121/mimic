# SPDX-License-Identifier: Apache-2.0
"""The part that stays when the Pico has gone. Its programs are in resident.pio.

    flow = learn(frame)             one packet from the laptop
    early(host, flow)               most of the pages, while the chip still does other work
    tape = switch(host, flow, addr) everything else, ready to be sent
    play(tape, xfer)                a few milliseconds later the chip is on its own

The chip then waits for UDP packets of that one flow. It checks the whole
header, the IPv4 and UDP checksums and the Ethernet checksum, and offers the
last eight bytes of a good packet on USB endpoint 1. It repeats them until the
computer acknowledges them. Runs on MicroPython."""
import resident_image as image
from mimic import isa
from mimic import regs as R
from mimic.host import Host, SMConfig
from mimic.spi import SpiBus

MARK = b"MIMIC-RX\x01\x08"      # the ten bytes before the eight that travel
BODY = 60                       # an Ethernet frame without its CRC
DM = 2                          # chip pads: USB D- is 2, D+ is 3
VPIN_PAGE_LSB = 27              # a machine asks for a page by writing pins 27 to 31
SYNC, IN, NAK = 0x80, 0x69, 0x5A
ACK_TIMEOUT = 67
SOURCE_WORD = (12, 15, 18, 21)  # resident.pio, `ip_checksum`: the SETs that hold two address bytes
MATCH_CHANGES = (20, 25, 27)    # resident.pio, `listen`: the words that depend on the USB address
KEPT = (0, 1, 31)               # pages the USB driver's own tables lie in until the switch


def _sum(data):
    total = 0
    for i in range(0, len(data), 2):
        total += data[i] << 8 | data[i + 1]
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return total


def learn(frame):
    """The header that every later packet must have, or None if this frame is
    not one of ours. The packet's number and its two checksums change, so
    they are zero here. frame has no CRC."""
    if len(frame) != BODY or frame[12:16] != b"\x08\x00\x45\x00" or frame[42:52] != MARK:
        return None
    if frame[16:18] != b"\x00\x2e" or frame[23] != 17 or frame[38:40] != b"\x00\x1a":
        return None
    if frame[20] & 0x3F or frame[21] or frame[40:42] == b"\x00\x00":
        return None                                 # a fragment, or no UDP checksum
    if _sum(frame[14:34]) != 0xFFFF:
        return None
    if _sum(frame[26:34] + b"\x00\x11\x00\x1a" + frame[34:]) != 0xFFFF:
        return None
    return frame[:18] + b"\0\0" + frame[20:24] + b"\0\0" + frame[26:40] + b"\0\0" + frame[42:52]


def _residual(data):
    value = _sum(data) ^ 0xFFFF
    return value >> 8 | (value & 0xFF) << 8


def _set(reg, value):
    return isa.encode_set(reg, value)


def pages(flow):
    """The 32 pages for this flow, as lists of instructions."""
    out = [[int(p[i:i + 4], 16) for i in range(0, 128, 4)] for p in image.PAGES]
    # A page that compares one word of the header builds it from seven SETs.
    for page, word in ((9, 0), (10, 1), (11, 2), (12, 3), (18, 7), (19, 8), (20, 9), (16, 5), (24, 11), (25, 12)):
        b = flow[4 * word:4 * word + 4]
        value = b[0] | b[1] << 8 | b[2] << 16 | b[3] << 24
        out[page][0] = _set(isa.SET_X, value >> 1 & 1 | (value & 1) << 1)
        for i in range(6):
            out[page][2 + 2 * i] = _set(isa.SET_X, value >> (2 + 5 * i) & 31)
    # What the two checksums must be, before the changing bytes.
    for page, value in ((13, _residual(flow[14:34])),
                        (21, _residual(flow[26:34] + b"\x00\x11\x00\x1a" + flow[34:]))):
        out[page][0] = _set(isa.SET_X, value & 1)
        for j in range(3):
            out[page][2 + 2 * j] = _set(isa.SET_X, value >> (1 + 5 * j) & 31)
    value = flow[26] | flow[27] << 8
    for j, at in enumerate(SOURCE_WORD):
        out[17][at] = _set(isa.SET_Y, value >> (5 * j) & 31)
    return out


def _symbols(raw):
    """USB's line code: two bits a symbol, bit 0 for D-."""
    level, ones, out = 2, 0, []
    for byte in raw:
        for k in range(8):
            if byte >> k & 1:
                ones += 1
            else:
                level ^= 3
                ones = 0
            out.append(level)
            if ones == 6:
                level ^= 3
                ones = 0
                out.append(level)
    return out


def _pack(pairs):
    value = 0
    for i, p in enumerate(pairs):
        value |= p << 2 * i
    return value


def _crc5(body):
    reg = 0x1F
    for i in range(11):
        top = reg >> 4 & 1
        reg = reg << 1 & 0x1F
        if top ^ (body >> i & 1):
            reg ^= 5
    reg ^= 0x1F
    return sum((reg >> (4 - i) & 1) << i for i in range(5))


def request(address, endpoint):
    """The exact line symbols of the laptop's question to this endpoint."""
    body = address | endpoint << 7
    return _symbols(bytes([SYNC, IN, body & 0xFF, body >> 8 | _crc5(body) << 3]))


def _paged(program, wrap=None):
    cfg = SMConfig.for_program(program)
    cfg.set_set_pins(VPIN_PAGE_LSB, 5)
    cfg.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    if wrap:
        cfg.set_wrap(0, 31)
    return cfg


def _store(bus, page, words):
    bus.write(R.STORE_PTR, 32 * page)
    for word in words:
        bus.write(R.STORE_DATA, word)


def early(host, flow):
    """The pages that nothing else uses. The four machines may be running."""
    if len(flow) != 52:
        raise ValueError("expected a learned header")
    for page, words in enumerate(pages(flow)):
        if page not in KEPT:
            _store(host.bus, page, words)


class _Tape(SpiBus):
    """Keeps transactions instead of sending them. Neighbouring writes to one
    memory are joined. A read is only allowed of a register written before."""
    def __init__(self):
        self.kept, self.now = [], {}
        super().__init__(self._keep)

    def _keep(self, tx):
        if self.kept and tx[0] == self.kept[-1][0] and tx[0] & 0x7F in (R.IMEM_DATA, R.STORE_DATA):
            self.kept[-1].extend(tx[1:])
        else:
            self.kept.append(bytearray(tx))
        return tx

    def write(self, addr, data):
        self.now[addr] = data
        super().write(addr, data)

    def read(self, addr):
        return self.now[addr]


def switch(host, flow, address, endpoint=1):
    """The SPI transactions that end what the chip does now and start the
    resident programs, as a list of bytes. Nothing is sent."""
    if not 0 < address < 128 or not 0 < endpoint < 16:
        raise ValueError("expected a USB address and an endpoint")
    tape = _Tape()
    tape.hostw = dict(getattr(host.bus, "hostw", {}))
    twin = Host(tape)
    for name in ("_enable", "_crc_routed", "_second_match", "_rx48", "_pio_options"):
        setattr(twin, name, getattr(host, name))        # clear() undoes what is set, and only that
    tape.write(R.STREAM_RX, 0)
    twin.clear()
    _install(twin, flow, address, endpoint)
    return tape.kept


def play(tape, xfer):
    for tx in tape:
        xfer(tx)


def _install(host, flow, address, endpoint):
    bus = host.bus
    host.manchester_rx_clock(48, follow=True)
    host.coder_config(nrzi=False, stuff=0, pair=6, manchester=True)
    host.crc_config(0, 32, 0x04C11DB7, residue=0xC704DD7B, init_ones=True)
    host.crc_config(1, 16, 0x8005, init_ones=True, send_inverted=True)
    every = pages(flow)
    for page in KEPT:
        _store(bus, page, every[page])

    p = image.receive                                       # SM0: Ethernet in, and the CRC for USB
    host.load_program(p, 0)
    cfg = _paged(p, True)
    cfg.set_in_pins(R.VPIN_CRC_OK).set_jmp_pin(R.VPIN_LINE)
    cfg.set_coder().set_crc().set_sideset_pins(R.VPIN_CRC_LSB)
    cfg.set_in_shift(True, False, 32).set_out_shift(True, False, 32)
    cfg.set_watchdog(p.public["end"], 3).set_status_irq(5)
    host.sm_init(0, cfg)

    p = image.compare                                       # SM1: checks the packet, then makes the USB one
    host.load_program(every[9], 1)                          # not p: page 9 holds this laptop's address
    cfg = _paged(p, True)
    cfg.set_tx_link().set_mov_status(False, 1)
    cfg.set_in_shift(True, True, 32).set_out_shift(True, False, 32)
    cfg.set_in_pins(DM).set_jmp_pin(R.VPIN_MATCH).set_watchdog_ticks(0, ACK_TIMEOUT)
    host.sm_init(1, cfg)

    p = image.reply                                         # SM2: drives the USB pair
    host.load_program(p, 2)
    cfg = SMConfig.for_program(p)
    cfg.set_wrap(p.public["fetch"], 1)
    cfg.set_set_pins(DM, 2).set_sideset_pins(DM).set_out_pins(DM, 2)
    cfg.set_fifo_join("tx").set_status_irq(6).set_tx_link()
    cfg.set_jmp_pin(DM).set_out_shift(True, False, 32)
    host.sm_init(2, cfg, initial_pc=p.public["quiet"])
    host.put(2, _pack(_symbols(bytes([SYNC, NAK]))))
    host.sm_exec(2, isa.encode_pull())
    host.sm_exec(2, isa.encode_mov(isa.MOVD_Y, isa.MOV_OP_NONE, isa.SRC_OSR))
    host.sm_exec(2, _set(isa.SET_PINS, 2))

    target = request(address, endpoint)                     # SM3: listens for the laptop's question
    host.pin_match({DM: 0, DM + 1: 0})
    host.pin_match({DM: 0, DM + 1: 1}, second=True)
    bus.write(R.IRQ, 1 << 6 | 7)
    p = image.listen
    words = list(p.instructions)
    tail = target[32:]
    n = len(tail) + 2
    count, align, suffix = MATCH_CHANGES
    words[count] = _set(isa.SET_X, n - 1)
    words[align] = isa.encode_in(isa.SRC_NULL, 32 - 2 * n)
    words[suffix] = _set(isa.SET_Y, _pack(tail))
    host.load_program(words, 3)
    cfg = SMConfig.for_program(p)
    cfg.set_in_pins(DM).set_jmp_pin(R.VPIN_MATCH_B).set_wrap(p.wrap_target, len(words) - 1)
    cfg.set_in_shift(True, False, 32).set_tx_peek()
    host.sm_init(3, cfg, initial_pc=p.public["listen"])
    host.put(3, _pack(target[16:32]))
    host.sm_exec(3, isa.encode_pull())
    host.put(3, _pack(target[:16]))
    host.set_enabled(15)
