"""End-to-end checks of the reference model with real programs."""
import pytest

from mimic import isa
from mimic import regs as R
from mimic.asm import assemble_one
from mimic.host import SMConfig

from util import Bench, decode_uart, example

TX_PIN = 4
RX_PIN = 4


def setup_uart_tx(b, sm=0, div=3):
    prog = example("uart_tx")
    b.host.load_program(prog, sm)
    c = SMConfig.for_program(prog)
    c.set_out_shift(True, False, 32).set_out_pins(TX_PIN, 1).set_sideset_pins(TX_PIN)
    c.set_clkdiv_int_frac(div)
    b.host.sm_init(sm, c)
    b.host.sm_set_pins(sm, 1 << TX_PIN, 1 << TX_PIN)
    b.host.sm_set_pindirs(sm, 1 << TX_PIN, 1 << TX_PIN)
    return prog


def setup_uart_rx(b, sm=1, div=3):
    prog = example("uart_rx")
    b.host.load_program(prog, sm)
    c = SMConfig.for_program(prog)
    c.set_in_pins(RX_PIN).set_jmp_pin(RX_PIN).set_in_shift(True, False, 32)
    c.set_clkdiv_int_frac(div)
    b.host.sm_init(sm, c)
    return prog


def test_uart_tx_waveform():
    b = Bench()
    setup_uart_tx(b, div=3)
    b.host.set_enabled(1)
    data = [0x55, 0x00, 0xFF, 0xA7, 0x31]
    for byte in data:
        b.host.put_blocking(0, byte)
        b.run(100)
    b.run(5 * 240 + 100)                     # 10 bits x 24 cycles per byte
    assert decode_uart(b.wave(TX_PIN), 8 * 3) == data
    assert b.oe[-1] & (1 << TX_PIN)


def test_uart_loopback_tx_to_rx():
    """TX on SM0 and RX on SM1, each with its own program, wired
    together by the internal loopback."""
    b = Bench()
    b.bus.write(R.SYSCFG, 1)
    setup_uart_tx(b, sm=0)
    setup_uart_rx(b, sm=1)
    b.host.enable_in_sync(0b11)
    sent = list(range(0, 256, 7))
    got = []
    for byte in sent:
        b.host.put_blocking(0, byte)
        while not b.host.rx_empty(1):
            got.append(b.host.get(1) >> 24)
    for _ in range(1000):                    # drain what is still in flight
        b.run(1)
        if not b.host.rx_empty(1):
            got.append(b.host.get(1) >> 24)
    assert got == sent
    assert b.model.irq == 0          # no framing errors


def test_spi_loopback():
    """MOSI is read back as MISO through the loopback."""
    b = Bench()
    b.bus.write(R.SYSCFG, 1)
    prog = example("spi_mode0")
    b.host.load_program(prog)
    c = SMConfig.for_program(prog)
    c.set_out_shift(False, True, 8).set_in_shift(False, True, 8)
    c.set_out_pins(0, 1).set_in_pins(0).set_sideset_pins(1)
    b.host.sm_init(0, c)
    b.host.sm_set_pindirs(0, 0b11, 0b11)
    # At 4 cycles per bit the two-flop input synchroniser is too slow for the
    # sample point; MISO is synchronous to our own SCK, so bypass it (the
    # pico-sdk SPI example does the same).
    b.bus.write(R.INPUT_SYNC_BYPASS, 1 << 0)
    b.host.set_enabled(1)
    sent = [0x12, 0x80, 0x01, 0xFE, 0x5A]
    got = []
    for byte in sent:
        b.host.put_blocking(0, byte << 24)
        got.append(b.host.get_blocking(0) & 0xFF)
    assert got == sent
    # SCK idles low and toggled 8 times per byte
    sck = b.wave(1)
    rises = sum(1 for a, c_ in zip(sck, sck[1:]) if (a, c_) == (0, 1))
    assert rises == 8 * len(sent)


COUNT = """
.program count
    set x, {n}
again:
    mov isr, x
    push
    jmp x-- again
halt:
    jmp halt
"""


def test_each_machine_has_its_own_program_memory():
    """Four different programs, all at address 0, one per machine."""
    b = Bench()
    for sm in range(4):
        prog = assemble_one(COUNT.format(n=sm + 2))
        b.host.load_program(prog, sm)
        b.host.sm_init(sm, SMConfig.for_program(prog))
    b.host.set_enabled(0b1111)
    b.run(60)
    for sm in range(4):
        assert [b.host.get(sm) for _ in range(sm + 3)] == list(range(sm + 2, -1, -1))


def test_one_load_can_go_to_every_machine():
    """With all machines selected (the state after reset) a program is written
    once and every machine runs it: PIO's single shared memory."""
    b = Bench()
    prog = assemble_one(COUNT.format(n=3))
    assert b.bus.read(R.IMEM_PTR) >> R.IMEM_PTR_MASK_LSB == 0b1111
    for w in prog.instructions:                  # no IMEM_PTR write at all
        b.bus.write(R.IMEM_DATA, w)
    for sm in range(4):
        b.host.sm_init(sm, SMConfig.for_program(prog))
    b.host.set_enabled(0b1111)
    b.run(40)
    for sm in range(4):
        assert [b.host.get(sm) for _ in range(4)] == [3, 2, 1, 0]


def test_a_program_can_be_read_back_through_its_machine():
    b = Bench()
    words = [(i * 0x1357 + 0x2468) & 0xFFFF for i in range(32)]
    b.host.load_program(words, [1, 2])
    assert b.host.read_program(1, 32) == words
    assert b.host.read_program(2, 32) == words
    assert b.host.read_program(0, 32) == [0] * 32            # untouched: jmp 0 everywhere
    b.bus.write(R.IMEM_PTR, (1 << 0) << R.IMEM_PTR_MASK_LSB | 30)
    for _ in range(3):                                       # the address wraps at 32
        b.bus.write(R.IMEM_DATA, 0xA042)
    assert b.host.read_program(0, 32) == [0xA042] + [0] * 29 + [0xA042] * 2
    with pytest.raises(ValueError):
        b.host.load_program([0] * 3, 0, offset=30)


def test_memory_write_too_soon_after_another_is_ignored():
    """The write sequencer needs two clocks per word. SPI words are at least
    sixteen clocks apart; on the raw bus a write in the next two clocks is
    dropped whole, address increment included."""
    b = Bench()
    b.model.step(0, ("w", R.IMEM_PTR, 0x100))
    for w in (0xA021, 0xA022, 0xA023, 0xA024):               # back to back
        b.model.step(0, ("w", R.IMEM_DATA, w))
    assert b.model.imem_ptr == 2
    b.run(4)
    assert b.model.imem[0][:3] == [0xA021, 0xA024, 0]


def test_stall_watchdog_vectors_out_of_a_dead_wait():
    src = """
    .program wdt
        wait 1 pin 0        ; pin never rises
        set x, 1            ; not reached
    public timeout:
        set x, 21
        mov isr, x
        push
    done:
        jmp done
    """
    prog = assemble_one(src)
    b = Bench()
    b.host.load_program(prog)
    c = SMConfig.for_program(prog)
    c.set_in_pins(2).set_watchdog(prog.public["timeout"], 4)
    b.host.sm_init(0, c)
    b.host.set_enabled(1)
    b.run(10)
    assert b.host.rx_empty(0)                # 16 stalled ticks not reached yet
    b.run(20)
    assert b.host.get(0) == 21
    assert b.bus.read(R.FDEBUG) >> R.FDEBUG_WDT_LSB & 1
    assert b.bus.read(R.INTR) >> 12 & 1


def test_fifo_join_gives_eight_deep_tx():
    b = Bench()
    c = SMConfig().set_fifo_join("tx")
    b.host.sm_init(0, c)
    for i in range(8):
        assert not b.host.tx_full(0)
        b.host.put(0, i)
    assert b.host.tx_full(0)
    b.host.put(0, 99)                        # dropped, flagged
    assert b.bus.read(R.FDEBUG) >> R.FDEBUG_TXOVER_LSB & 1
    for i in range(8):
        b.host.sm_exec(0, isa.encode_pull())
        b.host.sm_exec(0, isa.encode_mov(isa.MOVD_X, 0, isa.SRC_OSR))
        b.run(1)
        assert b.bus.read(R.sm_reg(0, R.SM_DBG_X)) == i
