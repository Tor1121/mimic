"""One full-speed interrupt report to one UDP datagram at 48 MHz."""
from binascii import crc32
from pathlib import Path
from struct import pack

from mimic import isa, regs
from mimic.asm import assemble
from mimic.drivers.usb_device import token_word, SYNC, PID
from mimic.host import SMConfig

TRIGGER = 0
DM, DP = 2, 3
TD = 4
FRAME_WORDS = 145
PROGRAMS = assemble(Path(__file__).with_name("relay.pio").read_text())


def _sum16(raw):
    total = sum((a << 8) + b for a, b in zip(raw[::2], raw[1::2]))
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return total ^ 0xFFFF


def _prefix(extra=b""):
    # In each 32-bit word and its bitwise complement the two pairs of
    # network-order 16-bit halves sum to 0xffff. No report can change
    # the UDP checksum. The Ethernet FCS does depend on the report.
    mac = bytes.fromhex("020000000002 020000000001 0800")
    addresses = bytes((192, 0, 2, 1, 192, 0, 2, 2))
    length = 26 + len(extra)
    ip = pack("!HHHHHH", 0x4500, length + 20, 0, 0x4000, 0x4011, 0) + addresses
    ip = ip[:10] + pack("!H", _sum16(ip)) + addresses
    udp = pack("!HHHH", 47000, 48000, length, 0)
    fmt = bytes((1, 8)) + extra
    pseudo = addresses + bytes((0, 17, 0, length))
    udp = udp[:6] + pack("!H", _sum16(pseudo + udp + fmt) or 0xFFFF)
    return mac + ip + udp + fmt


PREFIX = _prefix()
PREAMBLE = bytes.fromhex("55555555555555d5")


def _levels(data):
    return [sum((6 if b & (1 << (i + shift)) else 9) << (4 * i) for i in range(4))
            for b in data for shift in (0, 4)]


def prepare(host, *, address=11, endpoint=1, pid="DATA0", assisted=False):
    """Configure from reset with the request low. No report is known yet."""
    if not 1 <= address <= 127 or not 1 <= endpoint <= 15 or pid not in ("DATA0", "DATA1"):
        raise ValueError("expected a configured USB endpoint and DATA0 or DATA1")
    host.coder_config(nrzi=True, stuff=6, pair=DM)
    host.crc_config(1, 16, 0x8005, residue=0x800D, init_ones=True)
    host.pin_match({DM: 1, DP: 1})
    host.pin_match({DM: 0, DP: 0}, second=True)

    rx = PROGRAMS["report_rx"]
    cfg = SMConfig.for_program(rx)
    cfg.set_in_pins(DM).set_in_shift(True, True, 32).set_coder()
    cfg.set_sideset_pins(24).set_crc().set_jmp_pin(30)
    cfg.set_mov_status(False, 0).set_status_irq(6).set_watchdog_ticks(rx.public["reject"], 29)
    host.load_program(rx, 0)
    host.sm_init(0, cfg)
    host.put(0, (SYNC | PID[pid] << 8) << 16)
    host.sm_exec(0, isa.encode_pull())
    host.sm_exec(0, isa.encode_mov(isa.MOVD_Y, isa.MOV_OP_NONE, isa.SRC_OSR))
    host.put(0, 78)
    host.sm_exec(0, isa.encode_pull())

    guard = PROGRAMS["check_runs"]
    cfg = SMConfig.for_program(guard)
    cfg.set_in_pins(DM).set_jmp_pin(27).set_watchdog_ticks(guard.public["fault"], 29)
    if not assisted:
        cfg.set_set_pins(27, 5).set_sideset_pins(24).set_crc()
        cfg.set_tx_link().set_in_shift(True, True, 16).set_host_width(32, rx_top=True)
        cfg.set_out_shift(True, False, 32).set_mov_status(False, 1)
        cfg.extctrl |= 1 << regs.EXTCTRL_PAGES_LSB
    host.load_program(guard, 1)
    host.sm_init(1, cfg)
    host.sm_exec(1, isa.encode_set(isa.SET_Y, int(not assisted)))

    eth = PROGRAMS["frame_tx"]
    cfg = SMConfig.for_program(eth)
    cfg.set_jmp_pin(26).set_mov_status(False, 0).set_status_irq(4)
    cfg.set_out_pins(TD, 2).set_set_pins(TD, 2).set_fifo_join("tx")
    cfg.set_out_shift(True, True, 16)
    host.load_program(eth, 2)
    host.sm_init(2, cfg)
    host.put(2, FRAME_WORDS * 4 // 5 - 1)

    poll = PROGRAMS["poll_device"]
    cfg = SMConfig.for_program(poll)
    cfg.set_out_pins(DM, 2).set_set_pins(DM, 2).set_jmp_pin(DM).set_coder()
    cfg.set_out_shift(True, False, 32)
    host.load_program(poll, 3)
    host.sm_init(3, cfg)
    host.sm_set_pins(3, 1 << DP, 3 << DM)
    host.put(3, token_word("IN", address, endpoint))
    host.put(3, SYNC | PID["ACK"] << 8)

    if not assisted:
        # The CRC register is uncomplemented and shifts left. Only the
        # static MAC / IP / UDP header and format marker affect this seed.
        seed = int(f"{crc32(PREFIX) ^ 0xFFFFFFFF:032b}"[::-1], 2)
        host.crc_config(0, 32, 0x04C11DB7, init=seed, send_inverted=True)
        host.store_page(5, PROGRAMS["encode_tail"])
        start = _levels(PREAMBLE + PREFIX)
        host.store_write(0, start)
        host.store_write(FRAME_WORDS - 1, [0x0555])
        host.stream_rx(1, len(start), FRAME_WORDS - 1 - len(start))
        host.stream_tx(2, 0, FRAME_WORDS)
    host.enable_in_sync(15)


def forward(host):
    """Host-assisted reference. Read only validated USB data over SPI."""
    if not host.bus.read(regs.IRQ) & 1:
        return None
    if host.rx_level(0) != 2:
        raise RuntimeError("expected two fresh report words")
    body = PREFIX
    for _ in range(2):
        word = host.get(0)
        body += pack("<II", word, word ^ 0xFFFFFFFF)
    levels = _levels(PREAMBLE + body + pack("<I", crc32(body))) + [0x0555]
    assert len(levels) == FRAME_WORDS
    host.store_write(0, levels)
    host.stream_tx(2, 0, FRAME_WORDS)
    host.bus.idle(20)
    host.bus.write(regs.IRQ_FORCE, 1 << 4)
