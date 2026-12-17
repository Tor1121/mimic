"""Independent count of SPI turnaround at the second and ninth rises."""
from copy import deepcopy
from pathlib import Path

from mimic.asm import assemble
from mimic.drivers.spi_target import SpiTarget
from mimic.host import Host, ModelBus
from mimic.model import Mimic
from mimic.paths import span


def phases(model, pins):
    """Try every pause until the next one would repeat a state."""
    seen = set()
    while True:
        sm = model.sm[0]
        fifo = model.fifo[0]
        state = (tuple(vars(sm).values()), model.sync0, model.sync1,
                 model.pads_out, model.pads_oe, model.irq, tuple(fifo.tx), tuple(fifo.rx))
        if state in seen:
            return
        assert len(seen) < 64
        seen.add(state)
        yield deepcopy(model)
        model.step(pins)


def turnaround(model, boundary):
    # Start just before a rise. A 0 followed by a 1 makes the change
    # visible on MISO, including across the gap between the two bytes.
    times = set()
    for low in phases(model, 0):
        for _ in range(6):
            low.step(2)
        for high in phases(low, 2):
            assert high.pads_oe == 8 and high.pads_out == 0
            for age in range(1, 12):
                high.step(0)
                assert high.pads_oe == 8
                if high.pads_out == 8:
                    times.add(age)
                    break
            else:
                raise AssertionError("MISO never changed")
    print("  clocks from fall to", "bit nine" if boundary else "bit two", sorted(times))
    return times


def prepare(out, image, extra):
    source = Path(__file__).resolve().parents[3] / "sw/examples/spi_target.pio"
    text = source.read_text()
    if extra:
        anchor = "    jmp rise "
        assert text.count(anchor) == 1
        text = text.replace(anchor, "    nop\n" + anchor)
    prog = assemble(text)["spi_target"]
    model = Mimic()
    target = SpiTarget(Host(ModelBus(model, pads=lambda: 4)), 0, prog, 0, 3)
    assert model.sm[0].pc == 0 and model.sm[0].clkdiv == 1 << 16
    image(out, model, model.sm[0])
    print(f"localparam [4:0] PULL = {prog.labels['byte']};", file=out)
    # Both waits can be delayed by the watchdog. The extra instruction
    # lengthens only the path back to the rising WAIT.
    for label, clocks in (("fall", 2), ("rise", 3 + extra)):
        assert span(prog, prog.public["check"], prog.labels[label]).times == {clocks}
    target.queue(bytes([0x40, 0xff]))
    for _ in range(16):
        model.step(4)
    for _ in range(18):
        model.step(0)
    print("SPI", "with extra NOP" if extra else "as shipped")
    assert turnaround(deepcopy(model), False) == set(range(4, 7 + extra))
    for _ in range(7):
        for pins in (2, 0):
            for _ in range(6):
                model.step(pins)
    assert turnaround(model, True) == set(range(4, 9 + extra))
