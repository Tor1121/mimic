"""Atmel PDI (XMEGA AU manual 8331A, chapter 32), the programmer's side:
what the host does for the program in avr_pdi.pio.

The host loads one program into one machine, sets the CRC unit to "parity",
and from then on writes characters: one 16-bit word for each character of
an instruction, the last of them saying how many characters of answer the
chip is to take. PDI_CLK, the start, parity and stop bits, the change of
direction and the taking of the answer are the program's.

Two ways for the words to reach the machine:

- `Pdi.send(...)`: through the chip's store. The host writes the words of
  one or more instructions into the store, names a place for the answers,
  and starts the two streams; the chip feeds the machine and keeps what
  comes back. The host is then not in the timing at all, which is what
  lets the characters of an instruction follow one another with one IDLE
  bit between them at any rate.
- `Pdi.send(..., store=False)`: the words go into the TX FIFO over the
  host port, and the answers are read from the RX FIFO. A host that is
  slower than the line only makes the gaps between characters longer (the
  line is IDLE meanwhile and PDI_CLK goes on), which the manual allows.

Pads: PDI_DATA on one bidirectional pad (0 to 7), PDI_CLK on any pad.
PDI_CLK is the chip's clock divided by 2 * divider: 20 MHz from a 40 MHz
clock at divider 1.

At the end of the file: `PdiDevice`, the chip in the other role (a part of
it)."""
import pathlib

from mimic import regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

HERE = pathlib.Path(__file__).resolve().parent
PROGRAM = assemble((HERE / "avr_pdi.pio").read_text())["avr_pdi"]

BREAK = 0x0008                              # the word for a BREAK character (avr_pdi.pio)

# ---- the instruction set (section 32.5, figure 32-14) -----------------------------
LDS, LD, STS, ST, LDCS, REPEAT, STCS, KEY = 0x00, 0x20, 0x40, 0x60, 0x80, 0xA0, 0xC0, 0xE0
PTR_INDIRECT, PTR_POSTINC, PTR_DIRECT = 0, 1, 2      # *(ptr), *(ptr++), ptr
CS_STATUS, CS_RESET, CS_CTRL = 0, 1, 2
RESET_SIGNATURE = 0x59
NVM_KEY = 0x1289AB45CDD888FF


def le(value, size):
    """`size` bytes, the low byte first. (The manual does not say in so many
    words in which order the bytes of an address go; it says the pointer is
    updated "little-endian", the low byte first, and that is what is used
    here for everything.)"""
    return [(value >> (8 * i)) & 0xFF for i in range(size)]


def lds(address, asize=4, dsize=1):
    """(characters to send, characters of answer)."""
    return [LDS | (asize - 1) << 2 | (dsize - 1)] + le(address, asize), dsize


def sts(address, value, asize=4, dsize=1):
    return [STS | (asize - 1) << 2 | (dsize - 1)] + le(address, asize) + le(value, dsize), 0


def ld(ptr=PTR_INDIRECT, dsize=1, times=1):
    """`times`: after a REPEAT of times - 1."""
    return [LD | ptr << 2 | (dsize - 1)], dsize * times


def st(value, ptr=PTR_INDIRECT, dsize=1):
    """`value`: a number, or after a REPEAT of n - 1 a list of n numbers (the
    instruction is sent once and its data n times)."""
    values = value if isinstance(value, (list, tuple)) else [value]
    return [ST | ptr << 2 | (dsize - 1)] + [b for v in values for b in le(v, dsize)], 0


def ldcs(register):
    return [LDCS | register], 1


def stcs(register, value):
    return [STCS | register, value & 0xFF], 0


def repeat(count, size=1):
    """The next instruction is done count + 1 times."""
    return [REPEAT | (size - 1)] + le(count, size), 0


def key(value=NVM_KEY):
    return [KEY] + le(value, 8), 0


# ---- the words ---------------------------------------------------------------------
def word(byte, answer=0):
    assert 0 <= byte <= 0xFF and 0 <= answer <= 15
    return 6 | byte << 4 | answer << 12


def words(instruction):
    chars, answer = instruction
    if answer > 15:
        raise ValueError("the word has four bits for the length of the answer")
    return [word(b) for b in chars[:-1]] + [word(chars[-1], answer)]


def parity(byte):
    return bin(byte).count("1") & 1


def answer_char(top16):
    """A character of answer as the program leaves it (the top 16 bits of
    the RX word): (byte, parity is right)."""
    byte = (top16 >> 7) & 0xFF
    return byte, (top16 >> 15) == parity(byte)


class Pdi:
    def __init__(self, host, sm=0, data=0, clk=1, clk_hz=40e6, pdi_hz=1e6, prog=None,
                 store_tx=0x200, store_rx=0x300):
        assert 0 <= data <= 7, "PDI_DATA goes both ways: a bidirectional pad"
        self.host, self.sm, self.data, self.clk = host, sm, data, clk
        self.store_tx, self.store_rx = store_tx, store_rx
        prog = prog or PROGRAM
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_out_pins(data, 1).set_in_pins(data).set_jmp_pin(data)
        c.set_set_pins(24, 3)                       # the CRC unit's control pins
        c.set_sideset_pins(clk)
        c.set_out_shift(True, False, 32).set_in_shift(True, False, 32)
        c.set_mov_status(False, 1)                  # all-ones while the TX FIFO is empty
        c.set_crc()
        c.set_host_width(16, rx_top=True)
        c.set_clkdiv(clk_hz / (2 * pdi_hz))         # two ticks a cycle of PDI_CLK
        host.crc_config(0, 1, 1)                    # one bit, x + 1, from zero: even parity
        host.crc_config(1, 1, 1)
        host.sm_init(sm, c, initial_pc=prog.public["start"])
        # Enabling (figure 32-3): PDI_DATA high while PDI_CLK, the reset pin,
        # is still high; the program then makes the 16 cycles. What lies
        # between these writes and the enable below is the "longer than a
        # reset pulse, shorter than 100 us" of the manual: over SPI at an
        # eighth of a 40 MHz clock one write is 8 us.
        mask = 1 << data | 1 << clk
        host.sm_set_pins(sm, mask, mask)
        host.sm_set_pindirs(sm, mask & 0xFF, mask & 0xFF)
        host.set_enabled(1 << sm)

    # -- through the store
    def send(self, instructions, breaks=0, store=True, timeout=200_000):
        """Send `breaks` BREAK characters and then the instructions, each a
        pair as `lds()` and the others return. Returns the answers, one list
        of (byte, parity is right) for each instruction."""
        out = [BREAK] * breaks + [w for i in instructions for w in words(i)]
        n_answer = sum(a for _, a in instructions)
        h, sm = self.host, self.sm
        if store:
            h.store_write(self.store_tx, out)
            if n_answer:
                h.stream_rx(sm, self.store_rx, n_answer)
            h.stream_tx(sm, self.store_tx, len(out))
            for _ in range(timeout):
                if not h.stream_left()[1] and (not n_answer or not h.stream_left(rx=True)[1]) \
                        and self.idle():
                    break
            else:
                raise TimeoutError("the PDI did not answer")
            got = h.store_read(self.store_rx, n_answer)
        else:
            got = []
            for w in out:
                h.put_blocking(sm, w)
                while not h.rx_empty(sm):
                    got.append(h.get(sm))
            for _ in range(timeout):
                while not h.rx_empty(sm):
                    got.append(h.get(sm))
                if len(got) >= n_answer and self.idle():
                    break
            else:
                raise TimeoutError("the PDI did not answer")
        chars = [answer_char(w) for w in got]
        answers = []
        for _, a in instructions:
            answers.append(chars[:a])
            chars = chars[a:]
        return answers

    def idle(self):
        """Nothing waiting and the program in its idle loop."""
        return self.host.tx_empty(self.sm) and self.host.bus.read(R.sm_reg(self.sm, R.SM_ADDR)) in (16, 17)


# ---- the second role: the chip as the PDI (a part: LDS a2 m1 from the store) -------
def character(byte):
    """A byte as the store keeps it for `pdi_device`: the byte, its parity
    bit and the two stop bits."""
    return byte | parity(byte) << 8 | 3 << 9


class PdiDevice:
    """`pdi_device` on machine `sm`: answers "LDS, two bytes of address, one
    byte of data" from `memory` (up to 1,024 bytes), which is put into the
    store once. PDI_DATA on bidirectional pad `data`, PDI_CLK (an input) on
    the pad after it. After this the host has nothing to do."""

    def __init__(self, host, memory, sm=0, data=0, prog=None):
        assert 0 <= data <= 6 and len(memory) <= 1024
        self.host, self.sm = host, sm
        prog = prog or assemble((HERE / "avr_pdi.pio").read_text())["pdi_device"]
        host.store_write(0, [character(b) for b in memory])
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_in_pins(data).set_jmp_pin(data).set_out_pins(data, 1).set_set_pins(data, 1)
        c.set_in_shift(True, False, 32).set_out_shift(True, False, 32)
        c.set_host_width(32, rx_top=True)           # the store looks at the top 16 bits of a question
        c.set_watchdog(prog.public["top"], 12)      # PDI_CLK stopped for 102 us: start again
        host.sm_init(sm, c, initial_pc=prog.public["top"])
        host.bus.write(R.STREAM_RX, 1 << 31 | 1 << 30 | sm << 28)   # LOOK: this machine's pushes are questions
        host.set_enabled(1 << sm)
