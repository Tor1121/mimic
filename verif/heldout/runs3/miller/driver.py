"""One burst of raw bytes, MSB first. The machine does all line coding."""

from mimic.host import SMConfig


def transmit(host, program, data, sm=0, pin=12, baud=10_000_000, clk_hz=40_000_000):
    """Start with the line high. Reserve the TX stream and store from word 0.

    Allow the burst to finish before reusing the machine or its data.
    """
    if not 1 <= len(data) <= 1023:
        raise ValueError("expected 1..1023 bytes")
    cfg = SMConfig.for_program(program)
    cfg.set_sideset_pins(pin).set_out_shift(False, True, 8)
    cfg.set_clkdiv(clk_hz / (4 * baud))
    host.load_program(program, sm)
    host.sm_init(sm, cfg)
    host.sm_set_pins(sm, 1 << pin, 1 << pin)
    host.sm_set_pindirs(sm, 1 << pin, 1 << pin)
    # The store streams each 16-bit word twice in one FIFO entry.
    host.store_write(0, (byte << 8 for byte in data))
    host.stream_tx(sm, 0, len(data))
    host.set_enabled(1 << sm)


def arm_receiver(host, program, count, sm=1, pin=13, addr=512,
                 baud=10_000_000, clk_hz=40_000_000):
    """Receive count bytes starting with 00 (two bits), at a matched rate.

    Reserve count store words at addr, disjoint from any transmit buffer.
    """
    if not 1 <= count <= 1023 or not 0 <= addr <= 1024 - count:
        raise ValueError("receive buffer does not fit in the store")
    cfg = SMConfig.for_program(program)
    cfg.set_in_pins(pin).set_jmp_pin(pin).set_in_shift(False, True, 8)
    cfg.set_clkdiv(clk_hz / (4 * baud))
    host.load_program(program, sm)
    host.sm_init(sm, cfg)
    host.put(sm, 8 * count - 2)
    host.stream_rx(sm, addr, count)
    host.set_enabled(1 << sm)


def receive(host, count, addr=512, timeout=10000):
    """Wait for the armed capture and read its bytes."""
    for _ in range(timeout):
        if not host.stream_left(rx=True)[1]:
            return bytes(host.store_read(addr, count))
    raise TimeoutError("incomplete Miller capture")
