"""Programs from Raspberry Pi's pico-examples, run without modification.

Each test takes the `.pio` file from a pinned pico-examples checkout
(PIO_EXAMPLES), assembles it, configures the state machine the way the
example's own C init function does, and checks the behaviour at the pins with
a checker that knows the protocol but not the program.

This is what "PIO-compatible" is supposed to mean in practice.
"""
import pytest

from mimic import isa
from mimic import regs as R

from util import Bench, decode_uart, drive, official, pulses, runs, start

pytestmark = pytest.mark.usefixtures("pico_timing")

PIN = 4            # a bidirectional pad
CLK = 5


def loopback_bench():
    b = Bench()
    b.bus.write(R.SYSCFG, 1)          # pads read what the chip drives
    return b


def test_addition():
    """addition.pio: a program that adds two numbers using only decrements."""
    b = Bench()
    start(b, official("addition/addition.pio", "addition"))
    for x, y in [(0, 0), (1, 2), (200, 55), (7, 300)]:
        b.host.put(0, x)
        b.host.put(0, y)
        assert b.host.get_blocking(0, timeout=5000) == x + y


def test_squarewave():
    b = Bench()
    start(b, official("squarewave/squarewave.pio", "squarewave"), set_pins=(PIN, 1))
    b.run(60)
    assert b.oe[-1] >> PIN & 1
    assert set(runs(b.wave(PIN))) == {(1, 2), (0, 2)}


@pytest.mark.parametrize("name,shape", [("squarewave_wrap", {(1, 2), (0, 2)}),
                                        ("squarewave_fast", {(1, 1), (0, 1)})])
def test_squarewave_variants(name, shape):
    b = Bench()
    start(b, official(f"squarewave/{name}.pio", name), set_pins=(PIN, 1))
    b.run(40)
    assert set(runs(b.wave(PIN))) == shape


def test_hello():
    """hello.pio: the pin follows the low bit of each word written."""
    b = Bench()
    start(b, official("hello_pio/hello.pio", "hello"), enable=False, out_pins=(PIN, 1))
    drive(b, 0, {PIN: 0})
    b.host.set_enabled(1)
    for level in (1, 0, 1, 1, 0):
        b.host.put(0, level)
        b.run(6)
        assert b.model.pads_out >> PIN & 1 == level


def test_blink():
    """blink.pio: half period of (count + 3) ticks, count from the FIFO."""
    b = Bench()
    start(b, official("pio_blink/blink.pio", "blink"), enable=False, set_pins=(PIN, 1), tx=(9,))
    drive(b, 0, {PIN: 0})
    b.host.set_enabled(1)
    b.run(100)
    assert set(runs(b.wave(PIN))) == {(1, 12), (0, 12)}


@pytest.mark.parametrize("period,level", [(20, 5), (20, 19), (7, 0), (255, 128)])
def test_pwm(period, level):
    """pwm.pio: the period is loaded through exec'd instructions, the level
    through the FIFO, exactly as pwm.c does."""
    b = Bench()
    start(b, official("pwm/pwm.pio", "pwm"), enable=False, sideset_pins=(PIN,))
    drive(b, 0, {PIN: 0})
    b.host.put(0, period)                                   # pio_pwm_set_period()
    b.host.sm_exec(0, isa.encode_pull(False, False))
    b.host.sm_exec(0, isa.encode_out(isa.OUT_ISR, 32))
    b.host.set_enabled(1)
    b.host.put(0, level)                                    # pio_pwm_set_level()
    b.run(8 * (3 * period + 6))
    high = pulses(b.wave(PIN))[1:]
    low = pulses(b.wave(PIN), 0)[1:]
    assert len(high) >= 3
    assert set(high) == {3 * level + 2}
    assert {h + l for h, l in zip(high, low)} == {3 * period + 6}


def test_ws2812():
    """ws2812.pio at 2 clocks per tick: decode the pulse train by pulse width."""
    b = Bench()
    prog = start(b, official("ws2812/ws2812.pio", "ws2812"), enable=False,
                 sideset_pins=(PIN,), out_shift=(False, True, 24), fifo_join=("tx",),
                 clkdiv_int_frac=(2,))
    drive(b, 0, {PIN: 0})
    pixels = [0x00FF00, 0x123456, 0xA5C3E1, 0x000001, 0xFFFFFF]
    for grb in pixels:
        b.host.put(0, grb << 8)
    b.host.set_enabled(1)
    t1, t2, t3 = (prog.public[k] for k in ("T1", "T2", "T3"))
    b.run(len(pixels) * 24 * (t1 + t2 + t3) * 2 + 100)
    widths = pulses(b.wave(PIN))
    assert set(widths) <= {2 * t1, 2 * (t1 + t2)}
    bits = [int(w == 2 * (t1 + t2)) for w in widths]
    words = [int("".join(map(str, bits[i:i + 24])), 2) for i in range(0, len(bits), 24)]
    assert words == pixels


@pytest.mark.parametrize("receiver", ["uart_rx", "uart_rx_mini"])
def test_uart_tx_to_uart_rx(receiver):
    """The official transmitter and the official receivers, each in its own
    memory, joined by the internal loopback."""
    b = loopback_bench()
    mini = receiver == "uart_rx_mini"
    start(b, official("uart_tx/uart_tx.pio", "uart_tx"), sm=0, enable=False,
          out_shift=(True, False, 32), out_pins=(PIN, 1), sideset_pins=(PIN,),
          fifo_join=("tx",), clkdiv_int_frac=(2,))
    drive(b, 0, {PIN: 1})
    start(b, official("uart_rx/uart_rx.pio", receiver), sm=1, enable=False,
          in_pins=(PIN,), jmp_pin=(PIN,), in_shift=(True, mini, 8 if mini else 32),
          fifo_join=("rx",), clkdiv_int_frac=(2,))
    b.host.enable_in_sync(0b11)
    sent = [0x00, 0xFF, 0x55, 0xAA, 0x31, 0x80, 0x01]
    got = []
    for byte in sent:
        b.host.put_blocking(0, byte)
        b.run(200)
        while not b.host.rx_empty(1):
            got.append(b.host.get(1) >> 24)
    assert got == sent
    assert decode_uart(b.wave(PIN), 16) == sent         # and an independent decoder agrees
    assert not b.bus.read(R.IRQ)                        # no framing error raised


@pytest.mark.parametrize("name", ["spi_cpha0_cs", "spi_cpha1_cs"])
def test_spi_with_chip_select(name):
    """The SPI variants that also drive chip select from side-set and count
    bits in X: CS must frame every byte."""
    b = loopback_bench()
    mosi, sck, cs = 2, 4, 5                             # CS is the pin after SCK
    prog = official("spi/spi.pio", name)
    start(b, prog, enable=False, pc=prog.public["entry_point"], out_pins=(mosi, 1),
          in_pins=(mosi,), sideset_pins=(sck,), out_shift=(False, True, 8),
          in_shift=(False, True, 8))
    drive(b, 0, {mosi: 0, sck: 0, cs: 1})
    b.bus.write(R.INPUT_SYNC_BYPASS, 1 << mosi)
    b.host.sm_exec(0, isa.encode_set(isa.SET_X, 8 - 2))   # as pio_spi_cs_init() does
    b.host.sm_exec(0, isa.encode_set(isa.SET_Y, 8 - 2))
    mark = len(b.out)       # the two exec'd SETs side-set CS low for a cycle each, as on an RP2040
    b.host.set_enabled(1)
    sent = [0x96, 0x00, 0xFF, 0x5A]
    got = []
    for byte in sent:
        b.host.put(0, byte << 24)
        b.run(60)
        got.append(b.host.get(0) & 0xFF)
        assert b.model.pads_out >> cs & 1                 # released between bytes
    assert got == sent
    clk, dat, sel = (b.wave(p)[mark:] for p in (sck, mosi, cs))
    edge = (0, 1) if name == "spi_cpha0_cs" else (1, 0)
    bits = [dat[i] for i in range(1, len(clk)) if (clk[i - 1], clk[i]) == edge and not sel[i]]
    assert [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)] == sent
    assert len(pulses(sel, 0)) == len(sent)               # one CS pulse per byte


@pytest.mark.parametrize("name,ticks", [("spi_cpha0", 4), ("spi_cpha1", 4)])
def test_spi(name, ticks):
    """spi.pio, both clock phases, MOSI looped back to MISO. The bytes are also
    recovered from the SCK and MOSI waveforms by sampling on the proper edge."""
    b = loopback_bench()
    mosi, sck = PIN, CLK
    start(b, official("spi/spi.pio", name), enable=False, out_pins=(mosi, 1),
          in_pins=(mosi,), sideset_pins=(sck,), out_shift=(False, True, 8),
          in_shift=(False, True, 8))
    drive(b, 0, {mosi: 0, sck: 0})
    b.bus.write(R.INPUT_SYNC_BYPASS, 1 << mosi)         # as the example does for MISO
    b.host.set_enabled(1)
    sent = [0xA5, 0x00, 0xFF, 0x3C, 0x81]
    got = []
    for byte in sent:
        b.host.put(0, byte << 24)
        b.run(8 * ticks + 8)
        got.append(b.host.get(0) & 0xFF)
    assert got == sent
    clk, dat = b.wave(sck), b.wave(mosi)
    edge = (0, 1) if name == "spi_cpha0" else (1, 0)    # sample on rising / falling SCK
    bits = [dat[i] for i in range(1, len(clk)) if (clk[i - 1], clk[i]) == edge]
    assert [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)] == sent


def test_manchester_tx_to_rx():
    """manchester_encoding.pio: transmitter on one machine, receiver on
    another, set up as manchester_encoding.c does it."""
    b = loopback_bench()
    words = [0, 0x0FF0A55A, 0x12345678, 0xFFFFFFFF, 0x80000001]
    start(b, official("manchester_encoding/manchester_encoding.pio", "manchester_tx"),
          sm=0, enable=False, sideset_pins=(PIN,), out_shift=(True, True, 32),
          fifo_join=("tx",), tx=words)
    drive(b, 0, {PIN: 0})
    start(b, official("manchester_encoding/manchester_encoding.pio", "manchester_rx"),
          sm=1, enable=False, in_pins=(PIN,), jmp_pin=(PIN,),
          in_shift=(True, True, 32), fifo_join=("rx",))
    b.host.sm_exec(1, isa.encode_set(isa.SET_X, 1))
    b.host.sm_exec(1, isa.encode_set(isa.SET_Y, 0))
    b.host.sm_exec(1, isa.encode_wait(1, isa.WAIT_PIN, 0, 2))     # wait 1 pin 0 [2]
    b.host.set_enabled(0b10)
    b.host.set_enabled(0b01)
    b.run(len(words) * 32 * 12 + 100)
    assert [b.host.get(1) for _ in words] == words
    assert set(pulses(b.wave(PIN))[1:-1]) <= {6, 12}    # half-bit and full-bit pulses only


def test_differential_manchester_tx_to_rx():
    b = loopback_bench()
    words = [0x0FF0A55A, 0x12345678, 0x00000000, 0xFFFFFFFF]
    path = "differential_manchester/differential_manchester.pio"
    start(b, official(path, "differential_manchester_tx"), sm=0, enable=False,
          sideset_pins=(PIN,), out_shift=(True, True, 32), fifo_join=("tx",), tx=words)
    drive(b, 0, {PIN: 0})
    start(b, official(path, "differential_manchester_rx"), sm=1, enable=False,
          in_pins=(PIN,), jmp_pin=(PIN,), in_shift=(True, True, 32), fifo_join=("rx",))
    b.host.sm_exec(1, isa.encode_set(isa.SET_X, 1))
    b.host.sm_exec(1, isa.encode_set(isa.SET_Y, 0))
    b.host.set_enabled(0b10)
    b.host.sm_exec(0, isa.encode_pull(False, True))     # as the example: pull before enabling
    b.host.set_enabled(0b01)
    b.run(len(words) * 32 * 16 + 100)
    assert [b.host.get(1) for _ in words] == words


def test_quadrature_encoder_beside_another_program():
    """quadrature_encoder.pio must be loaded at address 0: it is a jump table
    indexed by the pin history, and it fills 32 words. On an RP2040 nothing
    else then fits in the block; here another machine runs its own program,
    also at address 0."""
    b = Bench()
    b.bus.write(R.INPUT_SYNC_BYPASS, 0xFFFF)
    start(b, official("squarewave/squarewave.pio", "squarewave"), sm=1,
          set_pins=(7, 1))
    a_pin = 2                                           # A on pad 2, B on pad 3
    start(b, official("quadrature_encoder/quadrature_encoder.pio", "quadrature_encoder"),
          sm=0, in_pins=(a_pin,), jmp_pin=(a_pin,), in_shift=(False, False, 32))
    gray = [0b00, 0b10, 0b11, 0b01]                     # {B, A}: B leads when counting up
    position, expect = 0, 0
    for step in [+1] * 23 + [-1] * 9 + [+1] * 2 + [-1] * 40:
        position += step
        expect += step
        b.pads_in = gray[position % 4] << a_pin
        b.run(13)                                       # the program needs 10 ticks per step
    while not b.host.rx_empty(0):                       # pio_sm_get() until the newest
        count = b.host.get(0)
    assert count == expect & 0xFFFFFFFF
    assert set(pulses(b.wave(7))) == {2}                # the other machine never noticed


def test_clocked_input():
    """clocked_input.pio: sample data on the rising edge of an external clock."""
    b = Bench()
    b.bus.write(R.INPUT_SYNC_BYPASS, 0xFFFF)
    data_pin = 2                                        # clock is the next pin up
    start(b, official("clocked_input/clocked_input.pio", "clocked_input"),
          in_pins=(data_pin,), in_shift=(False, True, 8))
    sent = [0xC3, 0x5A, 0x01]
    for byte in sent:
        for i in range(7, -1, -1):
            bit = byte >> i & 1
            b.pads_in = bit << data_pin
            b.run(4)
            b.pads_in |= 1 << (data_pin + 1)
            b.run(4)
    assert [b.host.get(0) for _ in sent] == sent


def test_st7789_lcd():
    """st7789_lcd.pio: the serial half of the LCD driver, 8 bits per word."""
    b = Bench()
    start(b, official("st7789_lcd/st7789_lcd.pio", "st7789_lcd"), enable=False,
          out_pins=(PIN, 1), sideset_pins=(CLK,), out_shift=(False, True, 8))
    drive(b, 0, {PIN: 0, CLK: 0})
    sent = [0x2A, 0x00, 0xFF, 0x81]
    for byte in sent:
        b.host.put(0, byte << 24)
    b.host.set_enabled(1)
    b.run(len(sent) * 16 + 20)
    clk, dat = b.wave(CLK), b.wave(PIN)
    bits = [dat[i] for i in range(1, len(clk)) if (clk[i - 1], clk[i]) == (0, 1)]
    assert [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, 32, 8)] == sent


def test_ws2812_parallel():
    """ws2812_parallel.pio: one bit for each of several strips per word."""
    b = Bench()
    base, strips = 2, 3
    prog = start(b, official("ws2812/ws2812.pio", "ws2812_parallel"), enable=False,
                 out_pins=(base, strips), out_shift=(True, True, 32), fifo_join=("tx",))
    drive(b, 0, {base + i: 0 for i in range(strips)})
    words = [0b101, 0b010, 0b111, 0b000, 0b110]
    for w in words:
        b.host.put(0, w)
    b.host.set_enabled(1)
    t1, t2, t3 = (prog.public[k] for k in ("T1", "T2", "T3"))
    b.run(len(words) * (t1 + t2 + t3) + 20)
    for i in range(strips):
        widths = pulses(b.wave(base + i))
        assert [int(w == t1 + t2) for w in widths] == [w >> i & 1 for w in words]
        assert set(widths) <= {t1, t1 + t2}


def test_apa102_mini():
    b = Bench()
    start(b, official("apa102/apa102.pio", "apa102_mini"), enable=False, out_pins=(PIN, 1),
          sideset_pins=(CLK,), out_shift=(False, True, 32), clkdiv_int_frac=(2,))
    drive(b, 0, {PIN: 0, CLK: 0})
    words = [0x00000000, 0xE5123456, 0xFFFFFFFF]
    for w in words:
        b.host.put(0, w)
    b.host.set_enabled(1)
    b.run(len(words) * 32 * 4 + 40)
    clk, dat = b.wave(CLK), b.wave(PIN)
    bits = [dat[i] for i in range(1, len(clk)) if (clk[i - 1], clk[i]) == (0, 1)]
    got = [int("".join(map(str, bits[i:i + 32])), 2) for i in range(0, len(words) * 32, 32)]
    assert got == words
