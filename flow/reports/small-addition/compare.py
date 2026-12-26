"""Run with either tree's model and Verilog replay. See docs/small-addition.md."""
from pathlib import Path

import pytest

from mimic import regs as R
from util import Bench, start

EXAMPLES = Path(__file__).resolve().parents[3] / "sw" / "examples"
CAPTURE = hasattr(R, "MATCH_IRQ")


@pytest.mark.parametrize("level", [False, True], ids=["irq", "level"])
@pytest.mark.parametrize("length", range(1, 8))
def test_deselection(level, length):
    program = "spi_reframe_level" if level else "spi_reframe"
    source = (EXAMPLES / (program + ".pio")).read_text()
    for offset in (0, 1, 2, 4, 8):
        for high in (1, 2, 4, 8):
            b = Bench()
            if level:
                b.host.pin_match({1: 0, 2: 0})
            else:
                b.host.pin_match({2: 1})
                b.bus.write(0x6C, 1)  # unused on main
            start(b, source, in_pins=(0,), in_shift=(False, True, 8),
                  jmp_pin=(1 if level else 16,))

            def send(bits):
                for bit in bits:
                    for sck in (0, 2):
                        b.pads_in = int(bit) | sck
                        b.run(8)

            prefix = "1011011"[:length]
            fresh = "0011100111000011"
            send(prefix)
            b.pads_in = 0
            b.run(offset)
            b.pads_in = 4
            b.run(high)
            send(fresh)
            b.pads_in = 0
            b.run(8)
            seen = []
            while not b.host.rx_empty(0):
                seen.append(b.host.get(0))
            stream = fresh if (level or CAPTURE) else prefix + fresh
            assert seen == [int(stream[:8], 2), int(stream[8:16], 2)], (offset, high)


@pytest.mark.parametrize("spare", [False, True])
def test_port_access(spare):
    """Compare ordinary Z80 I/O reads/writes with and without a spare machine."""
    b = Bench()
    iorq, wr, rd = 1 << 11, 1 << 12, 1 << 13
    idle = iorq | wr | rd
    b.pads_in = idle
    b.run(4)
    # A0..7 on 0..7, /IORQ, /WR, /RD on 11..13. Leave 8..10 to host SPI.
    address = {p: (0x42 >> p) & 1 for p in range(8)}
    if spare:
        # These traces use valid, four-clock reads or writes, no interrupt acknowledge.
        b.host.pin_match({**address, 11: 0})
        start(b, """
            .program watch_port
            .wrap_target
                wait 1 gpio 26
                jmp pin reading
                irq set 0
                jmp release
            reading:
                irq set 1
            release:
                wait 0 gpio 26
            .wrap
        """, jmp_pin=(12,))
    else:
        b.host.pin_match({**address, 11: 0, 12: 0, 13: 1})
        b.host.pin_match({**address, 11: 0, 12: 1, 13: 0}, second=True)
        b.bus.write(0x6C, 3)
    b.bus.write(R.INTE, 0x300)
    for events, flags in [([(0x41, wr), (0x43, rd)], 0), ([(0x42, wr)], 1),
                          ([(0x42, rd)], 2), ([(0x42, wr), (0x42, rd), (0x42, wr)], 3)]:
        b.bus.write(R.IRQ, 3)
        for addr, signal in events:
            for control in (idle, idle ^ iorq ^ signal, idle):
                b.pads_in = control | addr
                b.run(4)
        expected = flags if (CAPTURE or spare) else 0
        assert b.bus.read(R.CTRL) == int(spare)
        assert b.bus.read(R.IRQ) == expected
        assert (b.bus.read(R.INTR) >> 8) & 3 == expected
        assert b.model.host_irq() == bool(expected)
