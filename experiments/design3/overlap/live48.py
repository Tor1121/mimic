# SPDX-License-Identifier: Apache-2.0
"""Two-machine interrupt IN alongside 10BASE-T on the two-feature chip."""
from pathlib import Path

from mimic import isa, regs
from mimic.asm import assemble
from mimic.drivers.usb_device import PID, SYNC, token_word
from mimic.drivers.usb_reports import _crc16
from mimic.host import SMConfig


HERE = Path(__file__).parent
PROGS = assemble((HERE / "usb48.pio").read_text())
DM, DP = 2, 3
PAIR = 3 << DM


def _symbols(raw):
    """Encode bytes, low bit first. Each pair's bit 0 drives D-."""
    level = 2  # full-speed idle J
    ones = 0
    result = []
    for byte in raw:
        for pos in range(8):
            if byte & (1 << pos):
                ones += 1
            else:
                level ^= 3
                ones = 0
            result.append(level)
            if ones == 6:
                level ^= 3
                ones = 0
                result.append(level)
    return result


def _pack(pairs):
    return sum(symbol << (2*i) for i, symbol in enumerate(pairs))


def token_pairs(address, endpoint):
    """The exact request to listen for, without its end-of-packet."""
    if not (0 <= address < 128 and 0 <= endpoint < 16):
        raise ValueError("expected a seven-bit address and four-bit endpoint")
    return _symbols(token_word("IN", address, endpoint).to_bytes(4, "little"))


def report_words(report, toggle):
    data = bytes(report)
    if len(data) != 8 or toggle not in (0, 1):
        raise ValueError("expected an eight-byte report and a DATA0 or DATA1 toggle")
    head = bytes([SYNC, PID["DATA%d" % toggle]])
    pairs = _symbols(head + data + _crc16(data).to_bytes(2, "little"))
    # Even with 16 stuff bits, 8 + 2*(96 + 16) fits in 256 bits.
    stream = (_pack(pairs) << 8) | (len(pairs) - 1)
    return [stream >> bit & 0xffffffff for bit in range(0, 8 + len(pairs)*2, 32)]


def match_image(target, *, prefetch=False):
    """Runtime constants for the tail beyond the first 32 pairs."""
    p = PROGS["in_match"]
    words = p.instructions.copy()
    tail = target[32:]
    n = len(tail) + 2
    words[p.public["count"]] = isa.encode_set(isa.SET_X, n - 1)
    words[p.public["align"]] = isa.encode_in(isa.SRC_NULL, 32 - 2*n)
    words[p.public["suffix"]] = isa.encode_set(isa.SET_Y, _pack(tail))
    if prefetch:
        # The transmitter holds IRQ0 while driving the pair. Use this
        # time to load both constants. Only the release check remains
        # between the end of the drive and the next start-of-packet.
        assert p.wrap == len(words)-1 and words[-1] == isa.encode_irq(False, True, 0)
        words[-1] = isa.encode_irq(False, False, 0)
        start = words.index(isa.encode_wait(1, isa.WAIT_PIN, 0))
        count = isa.encode_set(isa.SET_X, 14)
        assert words[start+1] == count
        # Start the header one clock earlier. A mismatch after a late
        # handshake then catches its SE0. Restore the phase for the body.
        words[start], words[start+1] = count, words[start]
        body = words.index(count, start+2)
        words[body] = isa.encode_set(isa.SET_X, 14, 1)
        for i, insn in enumerate(words):
            if insn >> 13 == isa.OP_JMP and (insn & 31) > start:
                assert (insn & 31) < 31
                words[i] += 1
        words.insert(start+1, isa.encode_wait(0, isa.WAIT_GPIO, 16))
    return words


def install_match(host, address, endpoint, sm=1, *, prefetch=False):
    """Load but leave disabled. IRQ0 hands the line to the responder."""
    target = token_pairs(address, endpoint)
    host.pin_match({DM: 0, DP: 0})
    host.pin_match({DM: 0, DP: 1}, second=True)
    host.bus.write(regs.IRQ, (1 << 6) | 7)
    p = PROGS["in_match"]
    image = match_image(target, prefetch=prefetch)
    host.load_program(image, sm)
    cfg = SMConfig.for_program(p).set_in_pins(DM).set_jmp_pin(regs.VPIN_MATCH_B)
    if prefetch:
        cfg.set_wrap(p.wrap_target, len(image)-1)
    cfg.set_in_shift(True, False, 32).set_tx_peek()
    host.sm_init(sm, cfg, initial_pc=p.public["listen"])
    host.put(sm, _pack(target[16:32]))
    host.sm_exec(sm, isa.encode_pull())
    host.put(sm, _pack(target[:16]))


class Endpoint:
    """One addressed full-speed IN endpoint. Use after reset, on idle lines.

    Queue the next report outside a transaction. When the first one is
    acknowledged, toggle the PID, else supply the same data and PID to
    retry. Empty polls receive NAK. No enumeration or status endpoint.
    """

    def __init__(self, host, address, endpoint):
        self.host = host
        install_match(host, address, endpoint)
        p = PROGS["in_reply"]
        host.load_program(p, 2)
        cfg = SMConfig.for_program(p).set_in_pins(DM).set_jmp_pin(regs.VPIN_MATCH)
        cfg.set_set_pins(DM, 2).set_out_pins(DM, 2).set_out_shift(True, False, 32)
        quiet = p.public["quiet"]
        cfg.set_fifo_join("tx").set_status_irq(6).set_watchdog_ticks(quiet, 36)
        host.sm_init(2, cfg, initial_pc=quiet)
        host.put(2, _pack(_symbols([SYNC, PID["NAK"]])))
        host.sm_exec(2, isa.encode_pull())
        host.sm_exec(2, isa.encode_mov(isa.MOVD_Y, isa.MOV_OP_NONE, isa.SRC_OSR))
        host.sm_exec(2, isa.encode_set(isa.SET_PINS, 2))
        host.set_enabled(0b0110)

    def queue(self, report, toggle):
        """Fill while unpublished. NAK never reads the TX FIFO."""
        words = report_words(report, toggle)
        bus = self.host.bus
        if bus.read(regs.IRQ) & ((1 << 6) | 1) or not self.host.tx_empty(2):
            raise RuntimeError("wait for the previous report to finish")
        bus.write(regs.IRQ, 1 << 1)
        for word in words:
            self.host.put(2, word)
        bus.write(regs.IRQ_FORCE, 1 << 6)

    def acknowledged(self):
        """Compare the captured handshake after its reply window closes."""
        bus = self.host.bus
        if not bus.read(regs.IRQ) & (1 << 1):
            return False
        return bus.read(regs.sm_reg(2, regs.SM_DBG_ISR)) == _pack(_symbols([SYNC, PID["ACK"]]))
