"""FlexRay (Protocol Specification 2.1 Rev. A, chapters 3 and 4): the host's
side of flexray.pio.

The host does what the specification gives to the host and to
configuration, the chip does the rest:

  host   the header's fields and its CRC of 11 bits (4.2.8 and 4.5.2: the
         controller that sends does not compute it, it is computed
         beforehand and given to it by configuration), the payload,
         gdTSSTransmitter, the channel (A or B), the idle time after a
         frame, and for a frame of the dynamic segment the length of the
         DTS;
  chip   TSS, FSS, a BSS before every byte, the frame CRC of 24 bits, FES,
         DTS, the idle time after the frame, TxEN, and the symbols.

A frame is written into the store as one 16-bit word for each item of the
list at the top of flexray.pio, and a stream out of the store feeds the
machine's TX FIFO: at 10 Mbit/s a byte leaves every 40 clocks, which the
host port cannot keep up with and the stream (a word in two clocks) can.
"""
import pathlib
import sys

_SW = pathlib.Path(__file__).resolve().parents[4] / "sw"
if str(_SW) not in sys.path:
    sys.path.insert(0, str(_SW))

from mimic.asm import assemble          # noqa: E402
from mimic.host import SMConfig         # noqa: E402

SOURCE = (pathlib.Path(__file__).parent / "flexray.pio").read_text()
PROGRAMS = assemble(SOURCE)

# Appendix A, Table A-1
HCRC_SIZE, HCRC_INIT, HCRC_POLY = 11, 0x01A, 0x385
CRC_SIZE, CRC_POLY = 24, 0x5D6DCB
CRC_INIT = {"A": 0xFEDCBA, "B": 0xABCDEF}
PAYLOAD_WORDS_MAX = 127                 # cPayloadLengthMax, two-byte words
IDLE_DELIMITER = 11                     # cChannelIdleDelimiter, bits
CAS_LOW = 30                            # cdCAS, bits
TSS_MIN, TSS_MAX = 3, 15                # gdTSSTransmitter (Appendix B), bits
BITRATES = (10_000_000, 5_000_000, 2_500_000)

STORE_WORDS = 1024


def crc_bits(bits, size, init, poly):
    """4.5.1: the register shifts left; the bit that comes in is XORed with
    the bit that leaves, and if that is 1 the polynomial is XORed in."""
    reg, mask = init, (1 << size) - 1
    for b in bits:
        nxt = b ^ (reg >> (size - 1))
        reg = (reg << 1) & mask
        if nxt:
            reg ^= poly
    return reg


def bits_of(value, width):
    return [(value >> (width - 1 - i)) & 1 for i in range(width)]


def header_crc(sync, startup, frame_id, length):
    """4.5.2: over the sync frame indicator, the startup frame indicator,
    the frame ID and the payload length, in that order, each MSB first."""
    return crc_bits([sync, startup] + bits_of(frame_id, 11) + bits_of(length, 7),
                    HCRC_SIZE, HCRC_INIT, HCRC_POLY)


def header(frame_id, length, cycle, sync=0, startup=0, null=1, ppi=0, reserved=0, hcrc=None):
    """The five bytes of the header segment (4.2, Figure 4-1): reserved bit,
    payload preamble indicator, null frame indicator (0 is the null frame),
    sync frame indicator, startup frame indicator, frame ID (11), payload
    length in two-byte words (7), header CRC (11), cycle count (6).
    `hcrc`: a header CRC other than the right one (to see it refused)."""
    assert 1 <= frame_id <= 2047 and 0 <= length <= PAYLOAD_WORDS_MAX and 0 <= cycle <= 63
    if hcrc is None:
        hcrc = header_crc(sync, startup, frame_id, length)
    v = 0
    for value, width in ((reserved, 1), (ppi, 1), (null, 1), (sync, 1), (startup, 1),
                         (frame_id, 11), (length, 7), (hcrc, 11), (cycle, 6)):
        v = (v << width) | (value & ((1 << width) - 1))
    return list(v.to_bytes(5, "big"))


def frame_crc(data, channel="A"):
    """4.5.3: over header and payload as transmitted, MSB of each byte first."""
    return crc_bits([b for byte in data for b in bits_of(byte, 8)], CRC_SIZE, CRC_INIT[channel], CRC_POLY)


def crc_seed(channel="A"):
    """The 24 bits which, shifted into a frame-CRC register that holds zero,
    leave the channel's initialisation vector in it. (The chip's CRC unit
    starts from all zeros or all ones, FlexRay from 0xFEDCBA or 0xABCDEF.)
    From zero, 24 bits d leave d * x^24 mod P, so d = init * x^-24 mod P;
    x has an inverse because P has the constant term."""
    v = CRC_INIT[channel]
    for _ in range(CRC_SIZE):
        v = (v ^ CRC_POLY ^ (1 << CRC_SIZE)) >> 1 if v & 1 else v >> 1
    assert crc_bits(bits_of(v, 24), CRC_SIZE, 0, CRC_POLY) == CRC_INIT[channel]
    return list(v.to_bytes(3, "big"))


def frame_words(data, channel="A", tss=5, dts=0, idle=IDLE_DELIMITER):
    """One frame as the words of the store: `data` is header and payload,
    `tss` gdTSSTransmitter in bits, `dts` the LOW bits of a dynamic
    trailing sequence (0: a frame of the static segment, none), `idle`
    the bits of idle before whatever is queued next."""
    assert TSS_MIN <= tss <= TSS_MAX and 0 <= dts <= 255 and 0 <= idle - IDLE_DELIMITER <= 255
    assert 5 <= len(data) <= 5 + 2 * PAYLOAD_WORDS_MAX and len(data) % 2 == 1
    return ([len(data) - 1] + [b << 8 for b in crc_seed(channel)] + [(tss - 2) << 8]
            + [b << 8 for b in data] + [dts << 8, (idle - IDLE_DELIMITER) << 8])


def symbol_words(low, idle=IDLE_DELIMITER):
    """A symbol (3.2.1.2): `low` bits LOW with TxEN LOW, then `idle` bits
    of idle. The collision avoidance symbol and the media access test
    symbol: low = gdTSSTransmitter + CAS_LOW. A wakeup symbol: low =
    gdWakeupSymbolTxLow, idle = gdWakeupSymbolTxIdle; a wakeup pattern is
    pWakeupPattern of them in a row."""
    assert 2 <= low <= 257 and 0 <= idle - IDLE_DELIMITER <= 255
    return [0, 0, 0, 0, (low - 2) << 8, (idle - IDLE_DELIMITER) << 8]


def line_bits(data, channel="A", tss=5, dts=0):
    """The bits of one frame as the specification's Figures 3-2 and 3-3
    have them on TxD, written without the chip: the test compares the
    pads with this."""
    crc = frame_crc(data, channel)
    out = [0] * tss + [1]
    for byte in list(data) + list(crc.to_bytes(3, "big")):
        out += [1, 0] + bits_of(byte, 8)
    out += [0, 1]
    if dts:
        out += [0] * dts + [1]
    return out


class FlexRayTx:
    """One machine sends frames on pad `txd`; TxEN is the next pad up."""

    def __init__(self, host, sm, txd, channel="A", bitrate=10_000_000, clk_hz=40_000_000, tss=5,
                 store_base=0, program=None):
        assert channel in CRC_INIT
        self.host, self.sm, self.txd, self.channel, self.tss = host, sm, txd, channel, tss
        self.base = store_base
        prog = self.prog = program or PROGRAMS["flexray_tx"]
        host.crc_config(0, CRC_SIZE, CRC_POLY)          # set A: start value zero, sent as it is
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_out_pins(txd, 1).set_sideset_pins(txd)    # side-set: TxD, TxEN
        c.set_set_pins(24, 2)                           # CRC_EN, CRC_SEND
        c.set_out_shift(False, True, 8)                 # shift left, a byte to a FIFO word
        c.set_crc()
        c.set_clkdiv(clk_hz / (4 * bitrate))            # four ticks a bit
        host.sm_init(sm, c)
        mask = 3 << txd
        host.sm_set_pins(sm, mask, mask)                # TxD HIGH, TxEN HIGH: idle
        host.sm_set_pindirs(sm, mask, mask)
        host.set_enabled(1 << sm)

    def busy(self):
        return self.host.stream_left()[1] or not self.host.tx_empty(self.sm)

    def send(self, frames, dts=0, tss=None, idle=IDLE_DELIMITER):
        """Queue frames (each header and payload, as bytes) and return; the
        chip sends them one after another, `idle` bits apart."""
        self.queue([w for f in frames for w in frame_words(f, self.channel, tss or self.tss, dts, idle)])

    def send_cas(self, tss=None, idle=IDLE_DELIMITER):
        """A collision avoidance symbol, or a media access test symbol."""
        self.queue(symbol_words((tss or self.tss) + CAS_LOW, idle))

    def send_wakeup(self, low, idle, count):
        """A wakeup pattern: `count` wakeup symbols."""
        self.queue(symbol_words(low, idle) * count)

    def queue(self, words):
        while self.busy():
            pass
        assert self.base + len(words) <= STORE_WORDS, "more than the store holds at once"
        self.host.store_write(self.base, words)
        self.host.stream_tx(self.sm, self.base, len(words))

# ---- the other role: receiving ---------------------------------------------------
END_MARK = 0xFFFF


def parse_header(data):
    """The fields of the five header bytes, and whether the header CRC is
    the one 4.2.8 gives for them."""
    v = int.from_bytes(bytes(data[:5]), "big")
    f = dict(reserved=v >> 39 & 1, ppi=v >> 38 & 1, null=v >> 37 & 1, sync=v >> 36 & 1, startup=v >> 35 & 1,
             frame_id=v >> 24 & 0x7FF, length=v >> 17 & 0x7F, hcrc=v >> 6 & 0x7FF, cycle=v & 0x3F)
    f["hcrc_ok"] = f["hcrc"] == header_crc(f["sync"], f["startup"], f["frame_id"], f["length"])
    return f


class FlexRayRx:
    """One machine listens on input pad `rxd` (9 to 15) and the store keeps
    what it hears: `count` words from `store_base`. The CRC unit is this
    machine's while it listens, so a transmitter on the same chip cannot
    have it then: stop() before sending."""

    def __init__(self, host, sm, rxd, channel="A", bitrate=10_000_000, clk_hz=40_000_000,
                 store_base=512, count=512, program=None):
        assert 9 <= rxd <= 15, "CRC_OK must fall into the 16 bits the store keeps"
        self.host, self.sm, self.rxd, self.channel = host, sm, rxd, channel
        self.base, self.count = store_base, count
        prog = self.prog = program or PROGRAMS["flexray_rx"]
        host.crc_config(0, CRC_SIZE, CRC_POLY)          # residue 0: a good frame with its CRC leaves zero
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_in_pins(rxd).set_jmp_pin(rxd)
        c.set_set_pins(24, 1)                           # CRC_EN
        c.set_in_shift(False, True, 8)                  # shift left, a byte to a FIFO word
        c.set_out_shift(False, False, 32)
        c.set_crc()
        c.set_watchdog(prog.public["lost"], 4)                 # four bits without the falling edge
        c.set_clkdiv(clk_hz / (4 * bitrate))            # four ticks a bit
        host.sm_init(sm, c)
        seed = int.from_bytes(bytes(crc_seed(channel)), "big")
        host.put(sm, seed << 8)
        host.stream_rx(sm, self.base, self.count)
        host.set_enabled(1 << sm)

    def stop(self):
        self.host.set_enabled(1 << self.sm, False)

    def read(self):
        """The frames heard so far: for each a dict with `data` (header and
        payload), `crc` (the three trailer bytes as a number), `crc_ok` (the
        chip's CRC unit's verdict), `crc_ok_host` (the host's own sum over
        the same bytes), and the header's fields if there are five bytes."""
        left, _ = self.host.stream_left(rx=True)
        words = self.host.store_read(self.base, self.count - left)
        frames, cur, k = [], [], 0
        while k < len(words):
            if words[k] != END_MARK:
                cur.append(words[k] & 0xFF)
                k += 1
                continue
            if k + 1 >= len(words):
                break
            f = dict(data=cur[:-3], crc=int.from_bytes(bytes(cur[-3:]), "big"),
                     crc_ok=bool(words[k + 1] >> (24 - self.rxd) & 1))
            f["crc_ok_host"] = len(cur) >= 3 and frame_crc(f["data"], self.channel) == f["crc"]
            if len(cur) >= 8:
                f.update(parse_header(cur))
            frames.append(f)
            cur, k = [], k + 2
        return frames
