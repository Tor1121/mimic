# SPDX-License-Identifier: Apache-2.0
"""The store through the chip's pins (a study: docs/store-study.md; branch
hw/store-rtl, not in main). The host is the SPI master of test.py and the
library's own bus class; everything the store does here it does on the
whole chip, behind the SPI port, with the store's registers reached like
any others."""
import random

import cocotb

import test as chip
from mimic.asm import assemble_one
from mimic.host import SMConfig
from mimic.store import EXTCTRL_PAGES_LSB, StoreHost

FIRST = assemble_one(".program first\n set x, 2\nagain:\n mov pins, !null\n mov pins, null\n jmp x-- again\n set pins, 5\n")
SECOND = assemble_one(".program second\n.wrap_target\n mov pins, !null [2]\n mov pins, null [2]\n.wrap\n")


@cocotb.test()
async def store_through_the_pins(dut):
    """Words written and read back over SPI; a UART that sends twelve bytes
    out of the store; a program that goes on in another page by itself."""
    spi, bus, _ = await chip.start(dut)
    host = StoreHost(bus)
    uart, paged = [], []
    cocotb.start_soon(chip.record(dut, 4, uart))        # pad 12
    cocotb.start_soon(chip.record(dut, 5, paged))       # pad 13
    rnd = random.Random(5)
    words = [rnd.getrandbits(16) for _ in range(48)]
    text = b"Hello, store"
    got = {}

    def body():
        host.store_write(1000, words)                   # over the end of the memory, on purpose
        got["words"] = host.store_read(1000, len(words))
        got["ptr"] = bus.read(0x1B)

        prog = chip.example("uart_tx")
        host.load_program(prog, 0)
        c = SMConfig.for_program(prog)
        c.set_out_shift(True, False, 32).set_out_pins(chip.UART_TX_PIN, 1)
        c.set_sideset_pins(chip.UART_TX_PIN).set_clkdiv_int_frac(2)
        host.sm_init(0, c)
        host.sm_set_pins(0, 1 << chip.UART_TX_PIN, 1 << chip.UART_TX_PIN)
        host.set_enabled(0b01)
        bus.idle(20)
        host.store_write(200, list(text))
        host.stream_tx(0, 200, len(text))
        bus.idle(len(text) * 10 * 8 * 2 + 300)
        got["left"] = host.stream_left()

        host.load_program(FIRST, 1)
        c = SMConfig.for_program(FIRST)
        c.set_out_pins(13, 1).set_set_pins(27, 5).set_wrap(0, 31)
        c._field("extctrl", EXTCTRL_PAGES_LSB, 1, 1)
        host.sm_init(1, c)
        host.store_page(5, SECOND)
        got["start"] = len(paged)
        host.set_enabled(0b11)
        bus.idle(400)
        got["busy"] = host.page_busy()
    await chip.bridge(body)()

    assert got["words"] == words and got["ptr"] == (1000 + len(words)) % 1024
    assert bytes(chip.decode_uart(uart, 16)) == text and got["left"] == (0, False)
    wave = "".join(map(str, paged[got["start"]:]))
    first = wave.index("1001001")                       # FIRST: three pulses ...
    gap = wave.index("1110000", first)                  # ... then, after the swap, SECOND
    assert gap - first == 6 + 3 + 100, (first, gap)     # the last pulse, its two instructions, `set pins, 5`, the swap
    assert "1" not in wave[first + 7:gap]
    assert wave[gap:gap + 70] == "1110000" * 10 and got["busy"] == 0
