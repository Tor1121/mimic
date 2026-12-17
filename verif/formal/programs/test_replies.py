"""Exercise the deadline witnesses on the full core with -p recorder."""
from io import StringIO

from run import SW, image
from mimic.asm import assemble
from mimic.host import Host, ModelBus
from mimic.model import Mimic
from mimic.drivers.spi_target import SpiTarget
from usb_reply import prepare


def test_ep0_reply():
    prepare(StringIO(), image, 0)


def test_miso_at_byte_boundary():
    prog = assemble((SW / "examples/spi_target.pio").read_text())["spi_target"]
    for pause, low, wanted in ((15, 6, 0), (14, 7, 0), (14, 8, 1)):
        model = Mimic()
        target = SpiTarget(Host(ModelBus(model, pads=lambda: 4)), 0, prog, 0, 3)
        target.queue(bytes([0xaa, 0xff]))

        def hold(pads, clocks):
            for _ in range(clocks):
                model.step(pads)

        hold(4, 16)
        hold(0, 18)
        for i in range(8):
            assert model.pads_oe == 8 and model.pads_out == (8 if i % 2 == 0 else 0)
            hold(2, 6)
            duration = low if i == 7 else 6
            hold(0, duration + (pause if i == 6 else 0))
        # The first two witnesses reproduce the stale zero at the rise.
        assert model.pads_oe == 8 and model.pads_out == wanted << 3
        hold(2, 1)
        assert model.pads_oe == 8 and model.pads_out == 8
