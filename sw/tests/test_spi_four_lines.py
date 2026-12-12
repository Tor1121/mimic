"""FIFO data on four lines (SYSCFG.HOSTNIB_W, HOSTNIB_R).

With one of these bits set, the data of a transaction with a FIFO register
travels four bits to an SPI clock: a byte in two clocks, not eight. The
command byte and the status byte stay on one line, and so does every other
register (docs/registers.md, "SPI framing"; the Verilog is proven by
verif/formal/spi.sby and run through the pins by `fifo_data_on_four_lines`
in test/test.py).

These tests are about the host's side: the bus class, which follows what is
written to SYSCFG and picks the exchange, and the model of the port, which
counts the clocks and refuses an exchange the chip would misread."""
import pytest

from mimic import regs as R
from mimic.asm import assemble_one
from mimic.host import SMConfig
from mimic.sim import Sim
from mimic.spi import SpiBus

ECHO = assemble_one("""
    .program echo
    again:
        pull block
        mov isr, osr
        push block
        jmp again
""")
W, RD = 1 << R.SYSCFG_HOSTNIB_W_LSB, 1 << R.SYSCFG_HOSTNIB_R_LSB
OFF = 1 << R.SYSCFG_HOSTFILT_OFF_LSB
WORDS = [0x12345678, 0x9ABCDEF0, 0x0F1E2D3C, 0x80000001]


def echoed(sim, mode, bits=32):
    """Four words into machine 1's TX FIFO in one transaction, moved by the
    machine to its RX FIFO and read back in one transaction. Returns the
    words read, and the clocks the writing and the reading took."""
    h = sim.host
    h.load_program(ECHO, 1)
    h.sm_init(1, SMConfig().set_host_width(bits))
    sim.bus.write(R.SYSCFG, mode)
    words = [w & ((1 << bits) - 1) for w in WORDS]
    t0 = len(sim.out)
    sim.bus.write_stream(R.sm_reg(1, R.SM_TXF), words)
    t1 = len(sim.out)
    h.set_enabled(1 << 1)
    sim.run(40)
    t2 = len(sim.out)
    got = sim.bus.read_stream(R.sm_reg(1, R.SM_RXF), 4)
    return got == words, t1 - t0, len(sim.out) - t2


@pytest.mark.parametrize("bits", (32, 16, 8))
@pytest.mark.parametrize("mode", (0, W, RD, W | RD))
def test_the_words_arrive_whichever_way_they_travel(mode, bits):
    ok, t_write, t_read = echoed(Sim(spi=True), mode, bits)
    assert ok
    data = 4 * bits // 8                                         # bytes of data in each transaction
    assert t_write == 64 + data * (16 if mode & W else 64) + 16  # the command byte, the data, chip select high
    assert t_read == 64 + data * (16 if mode & RD else 64) + 16


def test_four_lines_and_the_faster_clock_together():
    """Writes on four lines at a quarter of the chip's clock, which needs
    the spike filter switched off: a byte in eight clocks. With the filter
    on they run at a sixth: a byte in twelve. Reads stay at an eighth."""
    ok, t_write, t_read = echoed(Sim(spi=True, write_clk_per_bit=4), W | RD | OFF)
    assert ok
    assert t_write == 32 + 16 * 8 + 8
    assert t_read == 64 + 16 * 16 + 16
    ok, t_write, t_read = echoed(Sim(spi=True, write_clk_per_bit=4), W | RD)
    assert ok
    assert t_write == 48 + 16 * 12 + 12
    assert t_read == 64 + 16 * 16 + 16


def test_an_audio_stream_of_the_held_out_round_can_be_kept_fed():
    """What the held-out round's tdm_audio session ran into: 8 channels of
    32 bits at 48 kHz are 12.288 Mbit/s, a 32-bit word every 104 clocks of
    a 40 MHz chip. On one line a word takes 256 clocks, 192 at the faster
    clock for writes and 128 at the fastest (a quarter of the clock, with
    the spike filter off). On four lines it takes 64, 48 and 32."""
    need = 40e6 / (8 * 48000)                                    # clocks to a word on the wire: 104.2

    def clocks_per_word(sim, mode):
        sim.bus.write(R.SYSCFG, mode)
        sim.host.load_program(ECHO, 1)                           # a consumer, so the FIFO never fills
        sim.host.sm_init(1, SMConfig().set_in_shift(True, True, 32).set_out_shift(True, True, 32))
        t0 = len(sim.out)
        sim.bus.write_stream(R.sm_reg(1, R.SM_TXF), [0x55AA55AA] * 100)
        return (len(sim.out) - t0) / 100
    assert clocks_per_word(Sim(spi=True), 0) > 256 > need
    assert clocks_per_word(Sim(spi=True, write_clk_per_bit=6), 0) > 192 > need
    assert clocks_per_word(Sim(spi=True, write_clk_per_bit=4), OFF) > 128 > need
    assert clocks_per_word(Sim(spi=True), W) < 65 < need
    assert clocks_per_word(Sim(spi=True, write_clk_per_bit=6), W) < 49
    assert clocks_per_word(Sim(spi=True, write_clk_per_bit=4), W | OFF) < 33


def test_every_other_register_stays_on_one_line():
    sim = Sim(spi=True)
    sim.bus.write(R.SYSCFG, W | RD)
    t0 = len(sim.out)
    assert sim.bus.read(R.ID) == R.ID_VALUE
    assert len(sim.out) - t0 == 5 * 64 + 16
    assert sim.bus.read(R.SYSCFG) == W | RD
    sim.bus.write(R.sm_reg(2, R.SM_CLKDIV), 0x00030000)
    assert sim.bus.read(R.sm_reg(2, R.SM_CLKDIV)) == 0x00030000
    sim.host.load_program(ECHO, 3)                               # the program memory too
    assert sim.host.read_program(3, len(ECHO.instructions)) == ECHO.instructions
    sim.bus.write(R.SYSCFG, 0)                                   # and so the mode can always be left
    assert sim.bus.read(R.SYSCFG) == 0


def test_the_status_byte_comes_with_a_read_on_four_lines():
    sim = Sim(spi=True)
    ok, _, _ = echoed(sim, W | RD)
    assert ok
    sim.host.put(1, 0xCAFE0042)
    sim.run(40)
    assert sim.host.get(1) == 0xCAFE0042
    assert sim.bus.status == 0xF2                                # taken with the command byte: RX 1 not empty


def test_the_model_refuses_an_exchange_the_chip_would_misread():
    sim = Sim(spi=True)
    txf, rxf = R.sm_reg(0, R.SM_TXF), R.sm_reg(0, R.SM_RXF)
    with pytest.raises(ValueError, match="one line"):
        sim.spi.xfer_nibble(bytes([0x80 | txf, 1, 2, 3, 4]))     # the chip was not told
    sim.bus.write(R.SYSCFG, W)
    with pytest.raises(ValueError, match="four lines"):
        sim.spi.xfer(bytes([0x80 | txf, 1, 2, 3, 4]))            # the chip was told, the host forgot
    with pytest.raises(ValueError, match="one line"):
        sim.spi.xfer_nibble(bytes([rxf, 0, 0, 0, 0]))            # only writes were switched over
    with pytest.raises(ValueError, match="one line"):
        sim.spi.xfer_nibble(bytes([0x80 | R.CTRL, 0, 0, 0, 0]))  # not a FIFO register
    sim2 = Sim(spi=True, write_clk_per_bit=4)
    sim2.bus.write(R.SYSCFG, W)
    with pytest.raises(ValueError, match="four lines"):
        sim2.spi.xfer_write(bytes([0x80 | txf, 1, 2, 3, 4]))


def recording_bus(nibble=True):
    one, fast, four = [], [], []

    def xfer(tx):
        one.append(bytes(tx))
        return bytes([0xA5]) + bytes(len(tx) - 1)

    def xfer_write(tx):
        fast.append(bytes(tx))
        return bytes(len(tx))

    def xfer_nibble(tx):
        four.append(bytes(tx))
        return bytes([0x5A]) + bytes(len(tx) - 1)
    return SpiBus(xfer, xfer_write=xfer_write, xfer_nibble=xfer_nibble if nibble else None), one, fast, four


def test_the_bus_follows_what_is_written_to_syscfg():
    bus, one, fast, four = recording_bus()
    txf, rxf = R.sm_reg(2, R.SM_TXF), R.sm_reg(2, R.SM_RXF)
    bus.write(txf, 1)                                            # mode off: a write, at the faster clock
    bus.read(rxf)
    assert ([t[0] for t in one], [t[0] for t in fast], four) == ([rxf], [0x80 | txf], [])
    bus.write(R.SYSCFG, W)
    bus.write(txf, 2)
    bus.write_stream(txf, [3, 4])
    bus.read(rxf)                                                # reads were not switched over
    assert [t[0] for t in four] == [0x80 | txf, 0x80 | txf] and [t[0] for t in one] == [rxf, rxf]
    assert bus.status == 0xA5
    bus.write(R.SYSCFG, W | RD)
    bus.read(rxf)
    bus.read_stream(rxf, 2)
    assert [t[0] for t in four][2:] == [rxf, rxf]
    assert bus.status == 0x5A                                    # the status byte of a read on four lines counts
    bus.write(R.sm_reg(2, R.SM_CLKDIV), 0x10000)                 # other registers: never on four lines
    bus.write(R.IMEM_DATA, 0xE001)
    bus.read(R.ID)
    bus.poll()
    assert len(four) == 4
    bus.write(R.SYSCFG, 0)
    bus.write(txf, 5)
    bus.read(rxf)
    assert len(four) == 4


def test_a_bus_without_the_exchange_refuses_the_mode():
    bus, one, fast, four = recording_bus(nibble=False)
    with pytest.raises(ValueError, match="four data lines"):
        bus.write(R.SYSCFG, W)
    with pytest.raises(ValueError, match="four data lines"):
        bus.write(R.SYSCFG, RD | 1)
    assert not one and not fast                                  # nothing was sent
    bus.write(R.SYSCFG, 1)                                       # the other bits are no business of this rule
    assert [t[0] for t in fast] == [0x80 | R.SYSCFG]
