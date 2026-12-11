"""SDA 2506-5 on Mimic: what the host does. The program is in sda2506.pio.

`Controller`: the chip in the place of the microcontroller that owns the
memory. It drives CE and PHI, drives D for the control word and lets go of
it for a read. One machine, 22 instructions, no store.

The host builds one command word for each time CE goes low and collects
one word for each read; the program keeps the times.
"""
import pathlib
import sys

_SW = pathlib.Path(__file__).resolve().parents[4] / "sw"
if str(_SW) not in sys.path:
    sys.path.insert(0, str(_SW))

from mimic.asm import assemble            # noqa: E402
from mimic.host import SMConfig           # noqa: E402

PIO = pathlib.Path(__file__).with_name("sda2506.pio")

# The data sheet's numbers (characteristics table), in seconds.
T_H_MIN, T_H_MAX = 2.5e-6, 60e-6           # PHI high
T_L_MIN = 5e-6                             # PHI low
DELTA_T = 2.5e-6                           # an edge of CE to a change of D
T_CE = 5e-6                                # an edge of CE to an edge of PHI
T_HD = 2.5e-6                              # D steady before and after PHI's falling edge
T_DD = 2.5e-6                              # PHI's falling edge to the memory's bit
T_PROG_MIN, T_PROG_MAX = 10e-3, 20e-3      # erase time, write time
WORDS = 128


def programs(text=None):
    return assemble(PIO.read_text() if text is None else text)


# ---- control words, as the data sheet gives them ---------------------------------
def read_bits(addr):
    """A0..A6, CB = 0: the order on the wire."""
    return [(addr >> i) & 1 for i in range(7)] + [0]


def erase_bits(addr):
    """A0..A6, CB = 1."""
    return [(addr >> i) & 1 for i in range(7)] + [1]


def write_bits(addr, data):
    """D0..D7, A0..A6, CB = 1."""
    return [(data >> i) & 1 for i in range(8)] + erase_bits(addr)


def command(bits, level, wait):
    """The word sda2506.pio takes: the number of control bits, the bits,
    D's level while CE falls, the programming time (0: read)."""
    n = len(bits)
    if n not in (0, 8, 16) or not 0 <= wait < 512:
        raise ValueError("0, 8 or 16 control bits; a time of 9 bits")
    w = n | sum(b << (5 + i) for i, b in enumerate(bits))
    return w | (level & 1) << (5 + n) | wait << (6 + n)


class Controller:
    """`pin_d`: the data line, a bidirectional pad (0 to 7) with a pull-up
    outside, as the memory's open-drain output needs. `pin_clk`: PHI; CE
    is the pad after it. `tick`: the length of the program's tick in
    seconds, 2.5 us at the least (the data sheet's fastest: PHI high 2.5 us
    and low 5 us, 133,333 bits a second). `t_prog`: how long CE stays low
    for an erase or for a write."""

    def __init__(self, host, prog=None, sm=0, pin_d=0, pin_clk=1, clk_hz=40e6,
                 tick=2.5e-6, t_prog=15e-3, check=True):
        prog = prog or programs()["sda2506"]
        self.host, self.sm, self.prog = host, sm, prog
        div = clk_hz * tick
        if check and (tick < T_H_MIN or tick > T_H_MAX):
            raise ValueError("a tick is PHI's high time: 2.5 to 60 us")
        self.tick = tick
        # CE is low for 16 * (w + 1) ticks after the start pulse
        self.wait = max(1, -(-int(round(t_prog / tick)) // 16) - 1)
        if self.wait > 511:
            raise ValueError("programming time too long for this tick")
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_out_pins(pin_d, 1).set_set_pins(pin_d, 1).set_in_pins(pin_d)
        c.set_sideset_pins(pin_clk)
        c.set_out_shift(True, False, 32)               # the first bit on the wire is the lowest
        c.set_in_shift(True, False, 32)                # the first bit read ends lowest
        c.set_clkdiv(div)
        host.sm_init(sm, c, initial_pc=prog.public["start"])
        ctl = 3 << pin_clk
        host.sm_set_pins(sm, 2 << pin_clk, ctl)        # CE high, PHI low, before they are driven
        host.sm_set_pindirs(sm, ctl, ctl)
        host.set_enabled(1 << sm)

    # one call, one time CE goes low
    def start_read(self, addr):
        self.host.put_blocking(self.sm, command(read_bits(addr & 127), 1, 0))

    def result(self):
        """The byte of the oldest read."""
        return (self.host.get_blocking(self.sm) >> 24) & 0xFF

    def read(self, addr):
        self.start_read(addr)
        return self.result()

    def erase(self, addr):
        """The word becomes FF."""
        self.host.put_blocking(self.sm, command(erase_bits(addr & 127), 1, self.wait))

    def write(self, addr, data):
        """Write alone: zeros are made where `data` has them."""
        self.host.put_blocking(self.sm, command(write_bits(addr & 127, data & 255), 0, self.wait))

    def reprogram(self, addr, data):
        """Erase and write: the data and the address are entered once, CE
        goes low with D high (erase), and low again with D low (write)."""
        self.host.put_blocking(self.sm, command(write_bits(addr & 127, data & 255), 1, self.wait))
        self.host.put_blocking(self.sm, command([], 0, self.wait))

    def idle(self):
        """Nothing queued and the machine back at rest."""
        from mimic import regs as R
        return (self.host.tx_empty(self.sm)
                and self.host.bus.read(R.sm_reg(self.sm, R.SM_ADDR)) == self.prog.public["start"])


# ---- the other role: the chip as the memory ----------------------------------------
class MemoryChip:
    """The chip in the memory's place (sda2506_mem_read on machine `sm`,
    sda2506_mem_prog on the next). The 128 bytes are words 0 to 63 of the
    store. Reads are answered by the chip alone. `service` must be called
    within the programming time of every erase and write: it takes the
    command from the second machine and changes the byte in the store."""

    def __init__(self, host, progs=None, sm=0, pin_d=0, content=None):
        from mimic.store import STREAM_BYTES_LSB, STREAM_LOOK_LSB, STREAM_RX
        progs = progs or programs()
        self.host, self.rd, self.pg = host, sm, sm + 1
        content = list(content) if content is not None else [0xFF] * WORDS
        host.store_write(0, [content[2 * i] | content[2 * i + 1] << 8 for i in range(WORDS // 2)])
        for m, name in ((self.rd, "sda2506_mem_read"), (self.pg, "sda2506_mem_prog")):
            p = progs[name]
            host.load_program(p, m)
            c = SMConfig.for_program(p)
            c.set_in_pins(pin_d).set_out_pins(pin_d, 1).set_set_pins(pin_d, 1).set_jmp_pin(pin_d + 2)
            c.set_in_shift(True, False, 32)
            c.set_out_shift(True, False, 32)
            host.sm_init(m, c, initial_pc=p.public["start"])
        host.sm_set_pins(self.rd, 0, 1 << pin_d)               # D's latch: low. Only its direction moves
        host.sm_set_pindirs(self.rd, 0, 1 << pin_d)
        host.bus.write(STREAM_RX, 1 << 31 | 1 << STREAM_LOOK_LSB | 1 << STREAM_BYTES_LSB | self.rd << 28)
        host.enable_in_sync(1 << self.rd | 1 << self.pg)
        self.done = []

    def service(self):
        """Carry out the erases and writes the wire asked for."""
        while not self.host.rx_empty(self.pg):
            w = self.host.get(self.pg)
            erase, a, data = w >> 31, (w >> 23) & 0x7F, (w >> 15) & 0xFF
            word = self.host.store_read(a >> 1, 1)[0]
            old = (word >> 8 * (a & 1)) & 0xFF
            new = 0xFF if erase else old & data
            self.host.store_write(a >> 1, [word & ~(0xFF << 8 * (a & 1)) | new << 8 * (a & 1)])
            self.done.append(("erase", a, None) if erase else ("write", a, data))

    def content(self):
        words = self.host.store_read(0, WORDS // 2)
        return [b for w in words for b in (w & 0xFF, w >> 8)]
