"""Writing over SPI at a sixth and at a quarter of the chip's clock.

The chip samples the SPI clock with its own. A transaction that reads needs
SCK at an eighth of the chip's clock or slower, because the chip moves MISO
three clocks after SCK falls. A transaction that only writes needs no MISO.
The chip takes it at a sixth, and at a quarter once the port's spike filter
is switched off (SYSCFG.HOSTFILT_OFF): the filter wants two samples of each
level of SCK, and without it one is enough (docs/registers.md, "SPI
framing"; proven on the Verilog by the tasks `fastwrite` and
`fastwrite_off` of verif/formal/spi.sby and run through the pins by
`spi_writes_at_a_sixth_of_the_clock` and
`spi_writes_at_a_quarter_of_the_clock` in test/test.py).

These tests are about the host's side of it: the bus class that sends writes
through a second, faster exchange, and the model of the port that counts the
clocks. They hold the framing and the arithmetic; whether the chip takes
writes at that speed is the proof's and the whole-chip test's business."""
import pytest

from mimic import regs as R
from mimic.asm import assemble_one
from mimic.sim import Sim
from mimic.spi import SpiBus, SpiModel

ECHO = assemble_one("""
    .program echo
    again:
        pull block
        mov isr, osr
        push block
        jmp again
""")
WORDS = [0x12345678, 0x9ABCDEF0, 0x0F1E2D3C, 0x80000001]
OFF = 1 << R.SYSCFG_HOSTFILT_OFF_LSB


def quarter():
    """A port whose writes run at a quarter of the clock: the faster
    exchange, and the chip's spike filter switched off."""
    sim = Sim(spi=True, write_clk_per_bit=4)
    sim.bus.write(R.SYSCFG, OFF)
    return sim


def echoed(sim):
    """Four words into machine 1's TX FIFO in one transaction; the machine
    moves them to its RX FIFO; read them back. Returns the words read and
    the clocks the writing took."""
    h = sim.host
    h.load_program(ECHO, 1)
    h.sm_exec(1, 0x0000)                                         # jmp 0
    t0 = len(sim.out)
    sim.bus.write_stream(R.sm_reg(1, R.SM_TXF), WORDS)
    took = len(sim.out) - t0
    h.set_enabled(1 << 1)
    sim.run(40)
    return sim.bus.read_stream(R.sm_reg(1, R.SM_RXF), 4), took


def test_the_same_words_arrive_in_half_the_clocks():
    slow, t_slow = echoed(Sim(spi=True))
    fast, t_fast = echoed(quarter())
    assert slow == fast == WORDS
    assert t_slow == (1 + 16) * 64 + 16          # a command byte and 16 of data at 64 clocks each, then chip select high
    assert t_fast == (1 + 16) * 32 + 8

    def rate(took):                              # payload in bit/s at a 40 MHz chip clock
        return 16 * 8 * 40e6 / took
    assert 4.6e6 < rate(t_slow) < 5e6 and 9.2e6 < rate(t_fast) < 10e6


def test_with_the_spike_filter_on_a_write_takes_six_clocks_to_a_bit():
    """From reset the filter is on, and it wants two samples of each level
    of SCK: three clocks to a level, six to a bit. A port given four clocks
    to a bit runs at six until the filter is switched off, and the switch is
    one write."""
    def rate(took):                              # payload in bit/s at a 40 MHz chip clock
        return 16 * 8 * 40e6 / took
    for given in (4, 6):
        got, took = echoed(Sim(spi=True, write_clk_per_bit=given))
        assert got == WORDS
        assert took == (1 + 16) * 48 + 12
        assert 6.1e6 < rate(took) < 6.7e6
    sim = Sim(spi=True, write_clk_per_bit=4)
    t0 = len(sim.out)
    sim.bus.write(R.SYSCFG, OFF)                 # this write still at six clocks to a bit
    assert len(sim.out) - t0 == 5 * 48 + 12
    assert echoed(sim) == (WORDS, (1 + 16) * 32 + 8)
    sim.bus.write(R.SYSCFG, 0)                   # and the filter on again
    sim.host.set_enabled(1 << 1, False)
    assert echoed(sim) == (WORDS, (1 + 16) * 48 + 12)


def test_two_positions_fit_into_one_word_time_of_xy2_100():
    """What the held-out round's xy2-100 session ran into: a new X and a new
    Y, a FIFO word each to two machines, took 672 clocks over SPI, and a word
    on the wire at 2 MHz takes 400. At a quarter of the clock the two writes
    take 336. That needs the spike filter switched off: at a sixth, the
    most the filter allows, they take 504."""
    def two_writes(sim):
        t0 = len(sim.out)
        sim.host.put(0, 0x00012345)
        sim.host.put(1, 0x00054321)
        return len(sim.out) - t0
    assert two_writes(Sim(spi=True)) == 672
    assert two_writes(quarter()) == 336 < 400
    assert two_writes(Sim(spi=True, write_clk_per_bit=6)) == 504 > 400


def test_reads_keep_the_ordinary_clock_and_the_status_byte():
    """With a faster clock for writes, a read still takes 64 clocks a byte,
    and the status byte is the one the last transaction at the ordinary
    speed returned: a fast write does not replace it with what MISO happened
    to carry."""
    sim = quarter()
    t0 = len(sim.out)
    assert sim.bus.read(R.ID) == R.ID_VALUE
    assert len(sim.out) - t0 == 5 * 64 + 16                      # five bytes, then chip select high
    assert sim.bus.status == 0xF0                                # nothing in any FIFO
    for word in WORDS:
        sim.host.put(2, word)                                    # machine 2's TX FIFO is now full
    assert sim.bus.status == 0xF0                                # not looked at during the fast writes
    assert sim.bus.poll() == 0xB0                                # one byte at the ordinary speed: TX 2 full


def test_the_fast_exchange_refuses_what_the_chip_cannot_do():
    sim = Sim(spi=True, write_clk_per_bit=4)
    with pytest.raises(ValueError, match="read"):
        sim.spi.xfer_write(bytes([R.ID, 0, 0, 0, 0]))            # a read at the fast clock
    with pytest.raises(ValueError, match="four clocks"):
        SpiModel(sim.model_bus, write_clk_per_bit=3)
    with pytest.raises(ValueError, match="no faster clock"):
        Sim(spi=True).spi.xfer_write(bytes([0x80 | R.CTRL, 0, 0, 0, 0]))


def test_without_a_second_exchange_nothing_changes():
    """A bus given one exchange function sends everything through it, as
    before, and takes the status byte from every transaction."""
    sent = []

    def xfer(tx):
        sent.append(bytes(tx))
        return bytes([0xA5]) + bytes(len(tx) - 1)
    bus = SpiBus(xfer)
    bus.write(R.CTRL, 1)
    bus.write_stream(R.IMEM_DATA, [0xE001, 0x0000])
    assert sent == [bytes([0x80 | R.CTRL, 1, 0, 0, 0]), bytes([0x80 | R.IMEM_DATA, 0x01, 0xE0, 0x00, 0x00])]
    assert bus.status == 0xA5


def test_with_one_writes_go_fast_and_reads_do_not():
    slow, fast = [], []

    def xfer(tx):
        slow.append(bytes(tx))
        return bytes([0xA5]) + bytes(len(tx) - 1)

    def xfer_write(tx):
        fast.append(bytes(tx))
        return bytes([0xFF]) * len(tx)                           # whatever MISO carried
    bus = SpiBus(xfer, xfer_write=xfer_write)
    bus.read(R.ID)
    bus.write(R.CTRL, 1)
    bus.write_stream(R.IMEM_DATA, [0xE001])
    bus.read_stream(R.sm_reg(0, R.SM_RXF), 2)
    bus.poll()
    assert [t[0] for t in slow] == [R.ID, R.sm_reg(0, R.SM_RXF), R.FSTAT]
    assert [t[0] for t in fast] == [0x80 | R.CTRL, 0x80 | R.IMEM_DATA]
    assert bus.status == 0xA5
