"""IEEE 488 (GPIB): the host's side of `ieee488.pio`.

The chip is one device on the bus. Machine `sm` runs the source handshake
(it talks: commands with ATN as the Controller, data as a Talker) and
machine `sm + 1` the acceptor handshake (it listens: `gpib_acceptor` for a
Controller, `gpib_device` for an instrument with an address; an instrument
can also have machine `sm + 2` answer parallel polls). The host decides
which of the two is at work, as the bus's roles are decided by commands
and not by timing; each byte's handshake is the chip's.

    gpib = Gpib(host, programs())                 # machines 0 and 1
    gpib.interface_clear(); gpib.remote(True)     # IFC pulse, REN
    gpib.command([UNL, listen(5)])                # bytes with ATN
    gpib.send(b"*IDN?\\n", eoi=True)              # data, EOI with the last
    gpib.command([UNT, UNL, talk(5)]); gpib.listen()
    byte, eoi, atn = gpib.receive()

Wiring: pads 0..7 DIO1..DIO8; 8 EOI, 9 ATN, 10 IFC, 11 REN, 12 DAV,
13 NRFD, 14 NDAC, 15 SRQ. The output pads 8..15 are not open-collector:
each needs the bus driver a GPIB port has anyway, and its line is read
back on the input pad of the same number.

Command codes: primer 7.7 (UNL and UNT from the manual's table 6.2.3:
x0111111 and x1011111).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SW = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", "sw"))
if SW not in sys.path:
    sys.path.insert(0, SW)

from mimic.asm import assemble          # noqa: E402
from mimic.host import SMConfig         # noqa: E402
from mimic import regs as R             # noqa: E402

DIO, EOI, ATN, IFC, REN, DAV, NRFD, NDAC, SRQ = 0, 8, 9, 10, 11, 12, 13, 14, 15

# multiline commands (sent with ATN asserted)
GTL, SDC, PPC, GET, TCT = 0x01, 0x04, 0x05, 0x08, 0x09
LLO, DCL, PPU, SPE, SPD = 0x11, 0x14, 0x15, 0x18, 0x19
UNL, UNT = 0x3F, 0x5F


def listen(addr):
    """Listen address group: 01 and the five bits of the address, 0 to 30."""
    assert 0 <= addr <= 30
    return 0x20 | addr


def talk(addr):
    """Talk address group: 10 and the address."""
    assert 0 <= addr <= 30
    return 0x40 | addr


def secondary(n):
    """Secondary command group: 0x60 to 0x7F, after a talk or listen address."""
    assert 0 <= n <= 31
    return 0x60 | n


_SET_Y = assemble(".program p\n    pull\n    out y, 7\n")["p"].instructions[:2]


def programs(source=None):
    """The two assembled programs (or those of `source`, for tests that break one)."""
    if source is None:
        source = open(os.path.join(HERE, "ieee488.pio")).read()
    return assemble(source)


class Gpib:
    """`div`: chip clocks per tick of both machines. The source puts a byte
    on the lines five ticks before DAV, and the primer names no times, so
    1 is the default; a bus of real instruments wants the times of the
    standard itself, and `div` is where they are set."""

    def __init__(self, host, progs=None, sm=0, div=1):
        self.host, self.sm, self.acc, self.div = host, sm, sm + 1, div
        progs = progs or programs()
        src, acc = progs["gpib_source"], progs["gpib_acceptor"]
        self.lines = 0                              # EOI, ATN, IFC, REN as last sent
        # asserted is low on the wire: the output pads 8..15 inverted (all
        # lines let go from this write on), DIO, EOI and ATN read inverted
        host.bus.write(R.PAD_OUT_INV, 0xFF00)
        host.bus.write(R.PAD_IN_INV, 0x03FF)
        host.load_program(src, sm)
        c = SMConfig.for_program(src)
        c.set_out_pins(DIO, 12)
        c.set_sideset_pins(DAV)
        c.set_out_shift(True, False, 32)
        c.set_host_width(16)                        # a FIFO word is two bytes on the host port
        c.set_clkdiv(div)
        host.sm_init(sm, c)
        host.sm_set_pindirs(sm, 0, 0xFF)            # nothing driven,
        host.sm_set_pins(sm, 0, 0xFFFF)             # and every latch 0
        host.load_program(acc, self.acc)
        c = SMConfig.for_program(acc)
        c.set_in_pins(DIO)
        c.set_sideset_pins(NRFD)
        c.set_in_shift(False, False, 32)            # shift left: the ten bits end at the low end
        c.set_host_width(16)
        c.set_clkdiv(div)
        self.acc_cfg, self.acc_start = c, acc.public["start"]
        host.sm_init(self.acc, c, initial_pc=self.acc_start)
        host.set_enabled(1 << sm)                   # the acceptor only when asked: listen()

    # ---- the source: this device talks ---------------------------------------------
    def words(self, byte=0, lines_only=False):
        """The two FIFO words of one byte, with the lines as they are now."""
        return [self.lines << 8 | int(lines_only) << 12, byte & 0xFF]

    def _put(self, byte=0, lines_only=False):
        for word in self.words(byte, lines_only):
            self.host.put_blocking(self.sm, word)

    def _set(self, mask, on):
        self.lines = (self.lines | mask) if on else (self.lines & ~mask)

    def set_lines(self, byte=0):
        """The management lines as `self.lines` has them, `byte` on the data
        lines (0: all let go), no handshake."""
        self._put(byte, True)

    def command(self, codes):
        """Bytes with ATN asserted (the Controller's multiline commands)."""
        self._set(2, True)
        self._set(1, False)
        for code in codes:
            self._put(code)

    def send(self, data, eoi=True):
        """Data bytes (ATN let go). EOI is asserted with the last one if `eoi`,
        and let go when that byte has been accepted."""
        data = list(data)
        self._set(2, False)
        for k, byte in enumerate(data):
            self._set(1, eoi and k == len(data) - 1)
            self._put(byte)
        self._set(1, False)
        self.set_lines(0)                           # after the last handshake: EOI and the data lines let go

    def send_from_store(self, data, eoi=True, addr=0):
        """The same as `send`, but the words go into the store first and the
        chip feeds the machine from there: the bus then runs at its own
        pace and not at the host port's. At most 511 bytes (two words each;
        a stream cannot be the whole store, its start would be its end)."""
        data = list(data)
        words = []
        self._set(2, False)
        for k, byte in enumerate(data):
            self._set(1, eoi and k == len(data) - 1)
            words += self.words(byte)
        self._set(1, False)
        words += self.words(0, True)                # EOI and the data lines let go
        if addr + len(words) > 1024 or len(words) > 1022:
            raise ValueError("the store has 1,024 words: 511 bytes of a message")
        self.wait_idle()
        self.host.store_write(addr, words)
        self.host.stream_tx(self.sm, addr, len(words))

    def stream_done(self):
        self.host.bus.idle(6)
        return not self.host.stream_left()[1]

    def release(self):
        """Let ATN, EOI and the data lines go: somebody else may talk."""
        self._set(3, False)
        self.set_lines(0)

    def idle(self):
        """The source has sent everything and waits for the host."""
        return (self.host.tx_empty(self.sm)
                and self.host.bus.read(R.sm_reg(self.sm, R.SM_ADDR)) == 0)

    def wait_idle(self, timeout=100_000):
        for _ in range(timeout // 8):
            if self.idle():
                self.host.bus.idle(2)               # the pull itself
                return
            self.host.bus.idle(6)                   # (a host on the bench's direct bus could ask in every
                                                    # clock, and the store, which yields to the host, would wait)
        raise TimeoutError("the source handshake did not finish: no Listener answers")

    def remote(self, on=True):
        """REN (System Controller only)."""
        self._set(8, on)
        self.set_lines(0)

    def interface_clear(self, clocks=4000):
        """IFC asserted for `clocks` chip clocks (the manual's ABORT: at least
        500 us on a real bus; 4,000 clocks are 100 us at 40 MHz)."""
        self._set(3, False)
        self._set(4, True)
        self.set_lines(0)
        self.host.bus.idle(clocks)
        self._set(4, False)
        self.set_lines(0)

    def parallel_poll(self, settle=40):
        """EOI and ATN asserted together; the devices answer on the data
        lines, one line each; the host reads them from the PINS register."""
        self._set(1, False)
        self.set_lines(0)                               # first the data lines let go: the last
        self.wait_idle()                                # byte sent is still on them, and it is
        self._set(3, True)                              # the devices' turn to pull them
        self.set_lines(0)
        self.host.bus.idle(settle)
        answer = self.host.bus.read(R.PINS) & 0xFF      # true: PAD_IN_INV
        self._set(1, False)                             # EOI let go, ATN stays
        self.set_lines(0)
        self.wait_idle()
        return answer

    def request_service(self, on=True):
        """SRQ, as a device: asserted until the Controller has polled us."""
        self.host.sm_set_pins(self.acc, int(on) << SRQ, 1 << SRQ)

    def srq(self):
        """Is a device asking for service? (SRQ low on the wire.)"""
        return not (self.host.bus.read(R.PINS) >> SRQ) & 1

    # ---- the acceptor: this device listens -------------------------------------------
    def listen(self, on=True):
        """Start or stop taking part in the handshake as a Listener."""
        h = self.host
        if on:
            h.sm_init(self.acc, self.acc_cfg, initial_pc=self.acc_start)
            h.set_enabled(1 << self.acc)
        else:
            h.set_enabled(1 << self.acc, False)
            h.sm_set_pins(self.acc, 0, 3 << NRFD)       # NRFD and NDAC let go

    def instrument(self, address, progs=None):
        """Be a device with this address: machine `sm + 1` runs `gpib_device`
        in place of `gpib_acceptor`. It takes every command, and data only
        while the Controller has addressed us to listen; the host reads
        both with `receive` and answers with `send` when it has seen
        `talk(address)` and ATN let go."""
        h, prog = self.host, (progs or programs())["gpib_device"]
        h.set_enabled(1 << self.acc, False)
        h.load_program(prog, self.acc)
        c = SMConfig.for_program(prog)
        c.set_in_pins(DIO)
        c.set_sideset_pins(NRFD)
        c.set_jmp_pin(ATN)
        c.set_in_shift(False, False, 32)
        c.set_out_shift(True, False, 32)
        c.set_host_width(16)
        c.set_clkdiv(self.div)
        self.acc_cfg, self.acc_start = c, prog.public["start"]
        h.sm_init(self.acc, c, initial_pc=self.acc_start)
        h.put(self.acc, listen(address))            # Y: through the FIFO, with two instructions from the host
        for instr in _SET_Y:                        # `pull`, `out y, 7`
            h.sm_exec(self.acc, instr)
        h.set_enabled(1 << self.acc)

    def poll_answer(self, line, progs=None):
        """As an instrument that wants service: answer parallel polls on
        data line `line` (1..8, DIO1..DIO8) with machine `sm + 2`. None:
        answer no more."""
        h, m = self.host, self.sm + 2
        h.set_enabled(1 << m, False)
        if line is None:
            return
        prog = (progs or programs())["gpib_ppoll"]
        h.load_program(prog, m)
        c = SMConfig.for_program(prog)
        c.set_in_pins(DIO)
        c.set_set_pins(DIO + line - 1, 1)
        c.set_out_shift(True, False, 32)
        c.set_clkdiv(self.div)
        h.sm_init(m, c)
        h.set_enabled(1 << m)

    def receive(self, timeout=100_000):
        """One byte heard: (byte, EOI, ATN)."""
        word = self.host.get_blocking(self.acc, timeout)
        return word & 0xFF, bool(word >> 8 & 1), bool(word >> 9 & 1)

    def receive_until_eoi(self, limit=1 << 16, timeout=100_000):
        out = []
        while len(out) < limit:
            byte, eoi, _ = self.receive(timeout)
            out.append(byte)
            if eoi:
                break
        return bytes(out)

    def receive_to_store(self, count, addr=0):
        """Let the chip put the next `count` bytes heard into the store
        (a word each: the byte, EOI, ATN), at the bus's pace."""
        self.host.stream_rx(self.acc, addr, count)

    def received_in_store(self, count, addr=0):
        """Those words, when the stream has stopped: (byte, EOI, ATN) each."""
        self.host.bus.idle(6)
        if self.host.stream_left(rx=True)[1]:
            return None
        return [(w & 0xFF, bool(w >> 8 & 1), bool(w >> 9 & 1)) for w in self.host.store_read(addr, count)]
