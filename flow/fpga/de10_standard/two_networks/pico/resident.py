# SPDX-License-Identifier: Apache-2.0
"""The part that stays when the Pico has gone.

    flow = learn(frame)                    one packet from the laptop
    install(host, flow, address)           load it, for this USB address

The chip then waits for UDP packets of that one flow. It checks the whole
header, the IPv4 and UDP checksums and the Ethernet CRC, and offers the last
eight bytes of a good packet on USB endpoint 1. It repeats them until the
laptop acknowledges them. No register is touched after install().

These are the programs of experiments/design3/overlap (turnaround.py). Only
the constants below differ, and page 17, which compares any sender address.
Runs on MicroPython."""
import resident_image as image
from mimic import isa
from mimic import regs as R
from mimic.host import SMConfig

MARK = b"MIMIC-RX\x01\x08"      # the ten bytes before the eight that travel
BODY = 60                       # an Ethernet frame without its CRC
DM = 2                          # chip pads: USB D- is 2, D+ is 3
VPIN_PAGE_LSB = 27              # a machine asks for a page by writing pins 27 to 31
SYNC, IN, NAK = 0x80, 0x69, 0x5A
ACK_TIMEOUT = 67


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
    for j, at in enumerate(image.SOURCE_WORD):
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


def install(host, flow, address, endpoint=1):
    """Load everything and start. The host must have been cleared before."""
    if len(flow) != 52 or not 0 < address < 128 or not 0 < endpoint < 16:
        raise ValueError("expected a learned header, a USB address and an endpoint")
    bus = host.bus
    host.manchester_rx_clock(48, follow=True)
    host.coder_config(nrzi=False, stuff=0, pair=6, manchester=True)
    host.crc_config(0, 32, 0x04C11DB7, residue=0xC704DD7B, init_ones=True)
    host.crc_config(1, 16, 0x8005, init_ones=True, send_inverted=True)
    bus.write(R.STORE_PTR, 0)
    for page in pages(flow):
        for word in page:
            bus.write(R.STORE_DATA, word)

    p = image.receive                                       # SM0: Ethernet in, and the CRC for USB
    host.load_program(p, 0)
    cfg = _paged(p, True)
    cfg.set_in_pins(R.VPIN_CRC_OK).set_jmp_pin(R.VPIN_LINE)
    cfg.set_coder().set_crc().set_sideset_pins(R.VPIN_CRC_LSB)
    cfg.set_in_shift(True, False, 32).set_out_shift(True, False, 32)
    cfg.set_watchdog(p.public["end"], 3).set_status_irq(5)
    host.sm_init(0, cfg)

    p = image.compare                                       # SM1: checks the packet, then makes the USB one
    host.load_program(p, 1)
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
    count, align, suffix = image.MATCH_CHANGES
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
