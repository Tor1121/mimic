"""The register bus carried over SPI, as the chip's pins see it.

`SpiBus` turns register reads and writes into SPI transactions. It needs only
a function `xfer(tx_bytes) -> rx_bytes` that lowers chip select, exchanges the
bytes (mode 0, most significant bit first) and raises chip select again. The
same class is used by the whole-chip tests of the RTL and of the gate-level
netlist (test/test.py), by `SpiModel` below, and on the board that drives the
real chip (sw/board/), so the framing that reaches silicon is the framing that
was simulated.

Framing (src/mimic_spi.v): byte 0 is {W, ADDR[6:0]}; the chip answers it with
a status byte {TX not full [3:0], RX not empty [3:0]}. Data words follow,
least significant byte first, for as long as chip select is low, all to the
same register. A word is four bytes, except IMEM_DATA (two) and the FIFO
registers, whose width is set per machine in SMx_EXTCTRL.HOSTW.

Speed: the chip samples SCK with its own clock. A transaction that reads
needs SCK at no more than an eighth of that clock. One that only writes may
run at a quarter: the chip takes the data, but what it puts on MISO comes
too late to mean anything, the status byte included (docs/registers.md,
"SPI framing"). `SpiBus` takes a second exchange function for that.

Runs on MicroPython as well as CPython.
"""

from . import regs as R


def _bytes_per_word(addr, hostw, n_sm):
    if addr == R.IMEM_DATA:
        return 2
    if addr >= R.SM_BASE:
        sm = (addr - R.SM_BASE) // R.SM_STRIDE
        off = (addr - R.SM_BASE) % R.SM_STRIDE
        if sm < n_sm and off in (R.SM_TXF, R.SM_RXF):
            return hostw.get(sm, 4)
    return 4


def _hostw_bytes(extctrl):
    return (4, 1, 2, 4)[(extctrl >> R.EXTCTRL_HOSTW_LSB) & 3]


class SpiBus:
    """`read(addr)` / `write(addr, data)` for `mimic.host.Host`, plus streams.

    `idle(cycles)`, used by drivers that wait for the chip, calls `idle` if one
    was given (a simulation advances its clock there) and otherwise returns at
    once: on real hardware the SPI transactions themselves take long enough.

    `xfer_write`, if given, is the same exchange at a faster SPI clock (up to
    a quarter of the chip's). Writes go through it. What comes back on MISO
    at that speed is not looked at, so `status` stays what the last
    transaction at the ordinary speed returned.
    """

    def __init__(self, xfer, idle=None, n_sm=4, xfer_write=None):
        self.xfer = xfer
        self.xfer_write = xfer_write
        self._idle = idle
        self.n_sm = n_sm
        self.hostw = {}          # state machine -> bytes per FIFO word, as last written
        self.status = 0          # status byte of the last transaction

    def _xfer(self, tx):
        rx = self.xfer(tx)
        self.status = rx[0]
        return rx

    def _send(self, tx):
        """A transaction that only writes: at the faster clock if there is one."""
        if self.xfer_write is None:
            self._xfer(tx)
        else:
            self.xfer_write(tx)

    def _width(self, addr):
        return _bytes_per_word(addr, self.hostw, self.n_sm)

    def _note(self, addr, data):
        if addr >= R.SM_BASE and (addr - R.SM_BASE) % R.SM_STRIDE == R.SM_EXTCTRL:
            self.hostw[(addr - R.SM_BASE) // R.SM_STRIDE] = _hostw_bytes(data)

    def poll(self):
        """One byte on the wire: fetch the status byte, touch nothing."""
        self._xfer(bytes([R.FSTAT]))
        return self.status

    def write(self, addr, data):
        n = self._width(addr)
        self._send(bytes([0x80 | addr]) + (data & ((1 << 8 * n) - 1)).to_bytes(n, "little"))
        self._note(addr, data)

    def read(self, addr):
        n = self._width(addr)
        return int.from_bytes(self._xfer(bytes([addr]) + bytes(n))[1:], "little")

    def write_stream(self, addr, words):
        """Several words to one register (a FIFO, the program memory) in one
        transaction."""
        n = self._width(addr)
        mask = (1 << 8 * n) - 1
        self._send(bytes([0x80 | addr]) + b"".join((w & mask).to_bytes(n, "little") for w in words))
        for w in words:
            self._note(addr, w)

    def read_stream(self, addr, count):
        n = self._width(addr)
        raw = self._xfer(bytes([addr]) + bytes(n * count))[1:]
        return [int.from_bytes(raw[i:i + n], "little") for i in range(0, len(raw), n)]

    def idle(self, cycles=1):
        if self._idle is not None:
            self._idle(cycles)


class SpiModel:
    """The reference model behind an SPI port: `xfer(tx) -> rx`.

    Lets a script written for the chip (`Host(SpiBus(xfer))`) run on a PC with
    nothing changed but where `xfer` comes from. It works one transaction at a
    time: it reproduces what each transaction does and roughly how many clocks
    it takes (`clk_per_bit` clocks for each SPI bit), not the exact clock on
    which the chip's SPI block acts. The RTL's SPI block is checked by the
    whole-chip tests, not by this class.

    `write_clk_per_bit`, if given, is the speed of `xfer_write`, the exchange
    for transactions that only write. The chip takes those with four clocks
    to a bit; fewer is refused here, and so is a read at that speed.

    `bus` is a `mimic.host.ModelBus`.
    """

    def __init__(self, bus, clk_per_bit=8, write_clk_per_bit=None):
        if write_clk_per_bit is not None and write_clk_per_bit < 4:
            raise ValueError("a write needs at least four clocks to an SPI bit")
        self.bus = bus
        self.model = bus.model
        self.byte_clocks = 8 * clk_per_bit
        self.write_byte_clocks = None if write_clk_per_bit is None else 8 * write_clk_per_bit

    def _status(self):
        tx_not_full = rx_not_empty = 0
        for i, f in enumerate(self.model.fifo):
            tx_not_full |= (not f.tx_full) << i
            rx_not_empty |= (not f.rx_empty) << i
        return (tx_not_full << 4) | rx_not_empty

    def xfer(self, tx):
        return self._run(bytes(tx), self.byte_clocks)

    def xfer_write(self, tx):
        """A transaction that only writes, at the faster clock. MISO carries
        nothing a host can use at that speed: zeros are returned."""
        tx = bytes(tx)
        if self.write_byte_clocks is None:
            raise ValueError("this port was given no faster clock for writes")
        if tx and not tx[0] & 0x80:
            raise ValueError("a read needs the ordinary SPI clock")
        return bytes(len(self._run(tx, self.write_byte_clocks)))

    def _run(self, tx, byte_clocks):
        rx = bytearray([self._status()])
        self.bus.idle(byte_clocks)
        if not tx:
            return bytes()
        write, addr = tx[0] >> 7, tx[0] & 0x7F
        data = tx[1:]
        hostw = {i: {1: 1, 2: 2}.get(sm.hostw, 4) for i, sm in enumerate(self.model.sm)}
        pos = 0
        while pos < len(data):
            n = _bytes_per_word(addr, hostw, self.model.n_sm)
            chunk = data[pos:pos + n]
            if write:
                self.bus.idle(byte_clocks * len(chunk) - 3 * (len(chunk) == n))
                if len(chunk) == n:                  # an unfinished word is dropped
                    value = int.from_bytes(chunk, "little")
                    self.bus.write(addr, value)      # one clock, or three if sequenced
                    if not R.is_sequenced(addr, self.model.n_sm):
                        self.bus.idle(2)
                    if addr >= R.SM_BASE and (addr - R.SM_BASE) % R.SM_STRIDE == R.SM_EXTCTRL:
                        sm = (addr - R.SM_BASE) // R.SM_STRIDE
                        if sm < self.model.n_sm:
                            hostw[sm] = _hostw_bytes(value)
                rx.extend(bytes(len(chunk)))
            else:
                value = self.bus.read(addr)          # the side effect comes with the first bit
                rx.extend(value.to_bytes(n, "little")[:len(chunk)])
                self.bus.idle(byte_clocks * len(chunk) - 1)
            pos += n
        self.bus.idle(2 * byte_clocks // 8)     # chip select high between transactions
        return bytes(rx)
