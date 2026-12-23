"""Receive-only profiles for passive_rx.pio. Start with undriven pads."""

from ..host import SMConfig


def spi_supported(ticks_per_bit):
    """Minimum full period of the five-instruction passive loop."""
    return ticks_per_bit >= 5


def spi_program(programs, ticks_per_bit, select=True):
    """Use a stall watchdog where a half cycle allows checking and resuming."""
    if not spi_supported(ticks_per_bit):
        raise ValueError("SPI requires at least five ticks per bit")
    return programs["spi_guarded" if select and ticks_per_bit >= 12 else "spi_capture"]


def i2c_supported(setup, hold):
    """Allow a complete pair observation on either side of a START."""
    return min(setup, hold) >= 6


def capture(host, sm, program, pin, clock):
    """Install one listener. clock is in Hz. UART takes exactly 8x baud.

    SPI uses consecutive data, clock and active-low select pads. Caliper
    uses consecutive data and clock pads. The sensor expects a request
    count of 39 in TX when the external controller pulls low.
    """
    cfg = SMConfig.for_program(program).set_in_pins(pin).set_jmp_pin(pin)
    name = program.name
    if name == "uart_capture":
        cfg.set_in_shift(True, False, 32)
    elif name == "sensor_capture":
        cfg.set_in_shift(False, True, 32).set_clkdiv(clock / 1_000_000)
        cfg.set_watchdog(program.public["timeout"], 8)
    elif name in ("spi_capture", "spi_guarded"):
        if name == "spi_guarded":
            cfg.set_watchdog(program.public["check"], 4)
        cfg.set_in_shift(False, True, 8).set_jmp_pin(pin + 2)
    elif name == "caliper_capture":
        cfg.set_in_shift(True, False, 32).set_clkdiv(clock / 2_000_000)
        cfg.set_watchdog_ticks(program.public["armed"], 20000)
    else:
        raise ValueError(name)
    if name != "sensor_capture":
        cfg.set_fifo_join("rx")
    host.load_program(program, sm)
    host.sm_init(sm, cfg)
    host.set_enabled(1 << sm)


def caliper(word):
    """Return signed measurement and unit for a rising-edge scale."""
    fields = word >> 8
    count = fields & 65535
    if fields & (1 << 20):
        count = -count
    return (count / 2000, "in") if fields & (1 << 23) else (count / 100, "mm")


def pd_packet(bits, parse):
    """Handle acquisition on the second preamble bit, retaining all checks."""
    if bits[:63] == [1, 0] * 31 + [1]:
        bits = [0] + bits
    return parse(bits)


def pd_messages(words, parse):
    """Drain complete packets. Keep the input iterator alive across FIFO gaps.

    A timeout marker on its own carries no bits. An exact multiple of
    31 data bits also ends in that marker and must still be checked.
    """
    bits = []
    for word in words:
        bits.extend((word >> i) & 1 for i in range(word.bit_length() - 2, -1, -1))
        if word < 1 << 31:
            if bits or word != 1:
                try:
                    yield pd_packet(bits, parse)
                except ValueError:
                    yield None
            bits = []


def stop_capture(host, sm):
    """Stop before draining a finite capture. Queued words survive disable."""
    # After one idle tick the CTRL write coincides with the second
    # pipeline tick. The SM can see only previously sampled levels.
    host.bus.idle(1)
    host.set_enabled(1 << sm, False)
