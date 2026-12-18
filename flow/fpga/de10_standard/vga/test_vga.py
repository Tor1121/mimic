"""Judge driven pins against 640 x 480 timing, independently of the programs."""
from pathlib import Path

from mimic.asm import assemble
from mimic.host import Host
from mimic.spi import SpiBus, SpiModel
from mimic.store import MimicStore, StoreBus

import vga
import vga_programs


def clocks(dots):
    return round(dots * 48_000_000 / 25_175_000)


# Origin at falling sync on both axes. Round cumulative edges, not widths.
HS = clocks(96)
LEFT = clocks(96 + 48)
RIGHT = clocks(96 + 48 + 640)
LINE = clocks(96 + 48 + 640 + 16)
TOP = 2 + 33
LINES = TOP + 480 + 10
FRAME = LINE * LINES


def expected(image):
    """Bits 6..0 are VS, HS, unblank, I, B, G, R."""
    frame = bytearray()
    for y in range(LINES):
        vs = 0 if y < 2 else 64
        porch = vs | 32
        frame.extend(bytes([vs]) * HS)
        frame.extend(bytes([porch]) * (LEFT - HS))
        if TOP <= y < TOP + 480:
            row = image[(y - TOP) * len(image) // 480]
            # Nearest clock to each cell boundary, ties rounded up.
            last = 0
            for x, pixel in enumerate(row, 1):
                edge = (x * (RIGHT - LEFT) + len(row) // 2) // len(row)
                frame.extend(bytes([porch | 16 | pixel]) * (edge - last))
                last = edge
        else:
            frame.extend(bytes([porch]) * (RIGHT - LEFT))
        frame.extend(bytes([porch]) * (LINE - RIGHT))
    return frame


def check(pins):
    # Align once to VS. During the in-place upload a cell can be either
    # old or new, but even there sync, blanking and pixel phase must hold.
    start = pins.index(0)
    assert pins[:start] == b'\x60' * start
    bars, title = expected(vga.bars()), expected(vga.picture())
    assert len(pins) - start >= 5 * FRAME + 1
    final = (len(pins) - start - 1) // FRAME - 2
    for t, level in enumerate(pins[start:]):
        frame, pos = divmod(t, FRAME)
        if frame < final and level == bars[pos]:
            continue
        if frame >= 2 and level == title[pos]:
            continue
        line, clock = divmod(pos, LINE)
        raise AssertionError(f"frame {frame}, line {line}, clock {clock}: "
                             f"pins {level:02x}, bars {bars[pos]:02x}, title {title[pos]:02x}")


def test_programs():
    programs = assemble(Path(__file__).with_name("vga.pio").read_text())
    for name, prog in programs.items():
        assert getattr(vga_programs, name) == prog


def test_scanout():
    bus = StoreBus(MimicStore())
    vga.show(Host(bus), vga.bars())
    pins = bytearray()

    def sample(cycle, out, oe):
        assert oe == 0x7f
        pins.append(out & oe)

    bus.trace = sample
    bus.idle(2 * FRAME + LINE)
    # Rewrite only the store with the SPI port busy at 6 MHz.
    vga.update(Host(SpiBus(SpiModel(bus).xfer)), vga.picture())
    bus.idle(3 * FRAME)
    check(pins)


def test_checker_rejects_one_clock_faults():
    import pytest

    bars = expected(vga.bars())
    title = expected(vga.picture())
    trace = bars * 3 + title * 2 + title[:1]
    check(trace)
    first = TOP * LINE + LEFT
    for tick, mask in (
        (HS, 32),                 # late HS release
        (2 * LINE, 64),           # late VS release
        (first - 1, 16),          # unblank in the back porch
        (first, 1),               # missing red
        (2 * FRAME + HS, 32),     # bad sync during upload
        (4 * FRAME + first, 8),   # wrong intensity after frame wrap
    ):
        trace[tick] ^= mask
        with pytest.raises(AssertionError, match="pins"):
            check(trace)
        trace[tick] ^= mask
