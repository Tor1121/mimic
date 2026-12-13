"""Raw frames from docs/registers.md on the model of the port, independent of
the host driver: SYSCFG keeps five bits, writes take six clocks to a bit with
the spike filter on and four with it off. Written by a second AI tool in its
review of the filter (docs/ai-usage-log.md, December 12); unchanged."""
from mimic.host import ModelBus
from mimic.model import Mimic
from mimic.spi import SpiModel


def test_filter_frames():
    chip = Mimic()
    spi = SpiModel(ModelBus(chip), write_clk_per_bit=4)
    read = bytes.fromhex("0c 00 00 00 00")
    assert spi.xfer(read) == bytes.fromhex("f0 00 00 00 00")
    half = 3
    for value in (0xffffffff, 0xffffffe0, 16, 0, 15, 31, 0):
        start = chip.cycle
        spi.xfer_write(b"\x8c" + value.to_bytes(4, "little"))
        assert chip.cycle - start == 42 * 2 * half
        half = 2 if value & 16 else 3
        spi.xfer_write(bytes.fromhex("8c ff ff ff"))
        assert spi.xfer(read) == bytes([240, value & 31, 0, 0, 0])
    spi.xfer_write(bytes.fromhex("8b 34 12 00 00"))
    assert spi.xfer(bytes.fromhex("0e 00 00 00 00")) == bytes.fromhex("f0 43 4d 49 4d")
    assert spi.xfer(bytes.fromhex("0b 00 00 00 00"))[1:3] == b"\x34\x12"
