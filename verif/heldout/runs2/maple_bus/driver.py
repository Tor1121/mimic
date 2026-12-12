"""Maple bus on Mimic: what the host does. The programs are in maple_bus.pio.

`MapleTx`: the chip sends whole packets on SDCKA and SDCKB, as the
Dreamcast does (150 ns a phase) or as a peripheral does (250 ns a phase).
The host builds the packet (frame word, payload, checksum), writes it to
the store and starts a stream from the store to the machine's TX FIFO: the
chip then sends the packet by itself, however long it is. A short packet
can also go straight into the FIFO.

`MapleRx`: the chip reads packets from the two lines (see the program
maple_rx and REPORT.md for how far that goes).

From the specification (https://dreamcast.wiki/Maple_bus): a word is 32
bits and goes least significant byte first, each byte most significant bit
first. The frame word's bytes in the order they are sent: the number of
payload words, the sender's address, the recipient's address, the command.
The checksum is one byte, the XOR of every byte before it.
"""
import pathlib
import sys

_SW = pathlib.Path(__file__).resolve().parents[4] / "sw"
if str(_SW) not in sys.path:
    sys.path.insert(0, str(_SW))

from mimic.asm import assemble            # noqa: E402
from mimic import regs as R               # noqa: E402
from mimic.host import SMConfig           # noqa: E402

PIO = pathlib.Path(__file__).with_name("maple_bus.pio")
TICKS_PER_PHASE = 2


def programs(text=None):
    return assemble(PIO.read_text() if text is None else text)


# ---- the packet -----------------------------------------------------------------
def packet_bytes(command, recipient, sender, payload=()):
    """The bytes of a packet in the order they are sent, checksum last.
    `payload`: 32-bit words, 255 at the most."""
    payload = list(payload)
    if len(payload) > 255:
        raise ValueError("a packet carries 255 payload words at the most")
    out = [len(payload), sender & 0xFF, recipient & 0xFF, command & 0xFF]
    for w in payload:
        out += [(w >> s) & 0xFF for s in (0, 8, 16, 24)]       # least significant byte first
    crc = 0
    for b in out:
        crc ^= b
    return out + [crc]


START_PULSES = 4
RESET_PULSES = 14


def tx_words(data, pulses=START_PULSES):
    """Bytes as maple_tx wants them, 16 bits a word: pairs of bits less
    one, pulses of the start pattern less one, then the bytes two by two,
    the first in the high byte."""
    data = list(data)
    if len(data) % 2 == 0:
        raise ValueError("a packet is a number of 32-bit words and one byte")
    pairs = len(data) * 4
    data = data + [0]
    return [pairs - 1, pulses - 1] + [data[i] << 8 | data[i + 1] for i in range(0, len(data), 2)]


def parse(data):
    """Bytes of a packet as (command, recipient, sender, payload words), or
    None if the length or the checksum is wrong."""
    data = list(data)
    if len(data) < 5 or len(data) != 4 * data[0] + 5:
        return None
    crc = 0
    for b in data:
        crc ^= b
    if crc:
        return None
    words = [int.from_bytes(bytes(data[i:i + 4]), "little") for i in range(4, len(data) - 1, 4)]
    return data[3], data[2], data[1], words


# ---- sending ----------------------------------------------------------------------
class MapleTx:
    """`pin`: SDCKA; SDCKB is the pin after it. Both should be among pads
    0 to 7, which can be let go. `phase_ns`: the length of a phase; the
    divider is rounded to 1/256."""

    def __init__(self, host, progs, sm=0, pin=0, clk_hz=40e6, phase_ns=150, store_at=512, enable=True):
        self.host, self.sm, self.store_at = host, sm, store_at
        prog = progs["maple_tx"]
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_sideset_pins(pin).set_set_pins(pin, 2)
        c.set_in_pins(pin)                             # for its look at SDCKB before it starts
        c.set_out_shift(False, True, 16)               # shift left, autopull, 16 bits a FIFO word
        c.set_host_width(16)                           # the host's own writes: two bytes a word, as the store's
        c.set_fifo_join("tx")                          # eight words: a packet of one payload word, whole
        self.div = clk_hz * phase_ns * 1e-9 / TICKS_PER_PHASE
        c.set_clkdiv(self.div)
        self.phase_clocks = TICKS_PER_PHASE * self.div
        self.idle_pc = prog.public["idle"] + 1         # where it waits for a packet
        host.sm_init(sm, c, initial_pc=prog.public["idle"])
        if enable:
            host.set_enabled(1 << sm)

    def busy(self):
        """A packet is on its way: in the store, in the FIFO or on the lines."""
        return (self.host.stream_left()[1] or not self.host.tx_empty(self.sm)
                or self.host.bus.read(R.sm_reg(self.sm, R.SM_ADDR)) != self.idle_pc)

    def reset(self, store=True):
        """The reset sequence: a start pattern of fourteen pulses and no bits."""
        self._give([0, RESET_PULSES - 1], store)

    def send_bytes(self, data, store=True):
        """Any bytes (a whole number of words and one more byte) between a
        start and an end pattern."""
        self._give(tx_words(data), store)

    def _stream_done(self):
        """Wait until the stream before this one has put its last word into
        the FIFO.

        Two things about the chip decide how this is written. (1) In a
        clock in which the host uses the bus the store waits, so between
        two looks the host keeps off it: a host that asked in every clock
        (the model's bus can; SPI cannot) would stop the stream it is
        waiting for. (2) STREAM_TX's "running" bit goes to 0 when the last
        word has been taken out of the memory, which is before it has been
        written to the FIFO; with the FIFO full it waits in between, and a
        new stream started then throws it away. So after the bit, wait for
        room in the FIFO, and two clocks more."""
        while self.host.stream_left()[1]:
            self.host.bus.idle(16)
        while self.host.tx_full(self.sm):
            self.host.bus.idle(16)
        self.host.bus.idle(2)

    def _give(self, words, store):
        if store:
            self._stream_done()
            self.host.store_write(self.store_at, words)
            self.host.stream_tx(self.sm, self.store_at, len(words))
        else:
            for w in words:
                self.host.put_blocking(self.sm, w << 16 | w)

    def send(self, command, recipient, sender, payload=(), store=True):
        self.send_bytes(packet_bytes(command, recipient, sender, payload), store)

    def clocks(self, n_bytes):
        """Chip clocks a packet of n_bytes takes, with some to spare."""
        return int((n_bytes * 8 * 3 + 80) * self.phase_clocks) + 64


# ---- receiving ----------------------------------------------------------------------
def rx_packets(words):
    """The receiver's 16-bit words as packets: a list of byte lists. A
    packet of n payload words is 2n + 3 words, its checksum in the high
    byte of the last. Stops at a packet that is not whole."""
    out, i = [], 0
    while i < len(words):
        n = 2 * (words[i] >> 8) + 3
        if i + n > len(words):
            break
        data = [b for w in words[i:i + n] for b in (w >> 8, w & 0xFF)]
        out.append(data[:-1])
        i += n
    return out


class MapleRx:
    """`pin`: SDCKA; SDCKB is the pin after it. With `store_at`, the words
    go from the RX FIFO to the store by themselves (`store_words` of it),
    and the host reads them there when it likes; without, the host must
    take them from the FIFO (eight words deep) in time."""

    def __init__(self, host, progs, sm=1, pin=0, store_at=None, store_words=512, quiet_log2=13, enable=True):
        self.host, self.sm = host, sm
        self.store_at, self.store_words, self.taken = store_at, store_words, 0
        prog = progs["maple_rx"]
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_in_pins(pin).set_jmp_pin(pin + 1)
        c.set_in_shift(False, True, 16)                # shift left, autopush, two bytes a word
        c.set_out_shift(True, False, 32)
        c.set_fifo_join("rx")
        c.set_host_width(16)
        c.set_watchdog(prog.public["resync"], quiet_log2)
        host.sm_init(sm, c, initial_pc=prog.public["start"])
        if store_at is not None:
            host.stream_rx(sm, store_at, store_words)
        if enable:
            host.set_enabled(1 << sm)

    def words(self):
        """The words that have come since the last call."""
        if self.store_at is None:
            out = []
            while not self.host.rx_empty(self.sm):
                out.append(self.host.get(self.sm) & 0xFFFF)
            return out
        left, _ = self.host.stream_left(rx=True)
        have = self.store_words - left
        out = self.host.store_read(self.store_at + self.taken, have - self.taken) if have > self.taken else []
        self.taken = have
        return out
