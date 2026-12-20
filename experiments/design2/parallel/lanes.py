"""Send one 8N1 byte per output in the same ten bit times."""
from pathlib import Path

from mimic import regs
from mimic.asm import assemble
from mimic.host import SMConfig


PADS = tuple(k for k in range(16) if k != 11)  # output 11 always carries SPI MISO


def program():
    return assemble(Path(__file__).with_name("parallel_tx.pio").read_text())["parallel_tx"]


def group(first, count):
    if first not in PADS or not isinstance(count, int) or count <= 0:
        raise ValueError("Choose the first output and the number of lines")
    k = PADS.index(first)
    pins = PADS[k:k + count]
    if len(pins) != count:
        raise ValueError("Too many outputs")
    return pins


def config(prog, pins, cycles):
    if not isinstance(cycles, int) or not 4 <= cycles <= 4 * 65535:
        raise ValueError("Supply 4 to 262140 chip clocks per bit")
    cfg = SMConfig.for_program(prog)
    cfg.set_out_pins(pins[0], pins[-1] - pins[0] + 1)
    cfg.set_out_shift(True, True, 32).set_mov_status(False, 3)
    cfg.set_fifo_join("tx").set_clkdiv(cycles / 4)
    return cfg


def words(pins, payloads):
    """Transpose each column of bytes into eight 16-bit rows, low bit first."""
    rows = [bytes(row) for row in payloads]
    if len(rows) != len(pins) or not rows[0] or len(set(map(len, rows))) != 1:
        raise ValueError("Supply one nonempty message of equal length for each line")
    result = []
    for column in zip(*rows):
        for shift in range(0, 8, 2):
            low, high = 0, 0
            for pin, byte in zip(pins, column):
                lane = 1 << (pin - pins[0])
                if byte >> shift & 1:
                    low |= lane
                if byte >> (shift + 1) & 1:
                    high |= lane
            result.append(low | (high << 16))
    return result


class ParallelTx:
    """A single machine. Share one bit time and character boundary across all lines."""
    def __init__(self, host, first=0, count=5, cycles=417, sm=0):
        self.pins = group(first, count)
        self.host, self.sm = host, sm
        if sm not in range(4):
            raise ValueError("Choose a machine from 0 to 3")
        prog = program()
        self.idle = prog.public["idle"]
        cfg = config(prog, self.pins, cycles)
        mask = sum(1 << k for k in self.pins)
        cfg_word = host.bus.read(regs.SYSCFG)
        if (10 in self.pins and cfg_word & (1 << regs.SYSCFG_IRQ_PIN_EN_LSB) or
                mask & 0x700 and cfg_word & (1 << regs.SYSCFG_HOSTNIB_R_LSB)):
            raise ValueError("The host has reserved a requested output")
        host.load_program(prog, sm)
        host.sm_init(sm, cfg)
        host.sm_set_pins(sm, mask, mask)
        if mask & 0xFF:
            host.sm_set_pindirs(sm, mask, mask & 0xFF)
        self.running = False
        self.stream = False

    def done(self):
        """The last data bit has left the pins. Leave the lines high for stop."""
        if not self.running:
            return True
        if self.stream and self.host.stream_left()[1]:
            return False
        return (self.host.tx_empty(self.sm) and
                self.host.bus.read(regs.sm_reg(self.sm, regs.SM_ADDR)) == self.idle)

    def send(self, payloads, *, address=None):
        """Preload two bytes per line or stream a longer burst from the store."""
        data = words(self.pins, payloads)
        if address is None:
            if len(data) > 8:
                raise ValueError("Use the store for more than two bytes per line")
        elif not isinstance(address, int) or not 0 <= address <= 1024 - 2 * len(data):
            raise ValueError("Reserve eight store addresses per byte per line group")
        if not self.done():
            raise RuntimeError("The previous burst is still running")
        self.stream = address is not None
        if self.stream:
            if self.host.stream_left()[1]:
                raise RuntimeError("The store is already feeding a machine")
            self.host.store_write(address, data, wide=True)
            self.host.stream_tx(self.sm, address, len(data), wide=True)
        else:
            for word in data:
                self.host.put(self.sm, word)
        if not self.running:
            self.host.set_enabled(1 << self.sm)
            self.running = True
