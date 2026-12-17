"""CAN ACK timing from the received CRC delimiter, in ticks and chip clocks."""
import subprocess
import time

from run import HERE, SW

from mimic.asm import assemble
from mimic.drivers.can import CanNode
from mimic.host import Host, ModelBus
from mimic.model import Mimic
from mimic.paths import span

SOURCE = SW / "examples/can.pio"


def load(late=False, bit=48):
    source = SOURCE.read_text()
    if late:
        assert source.count("\nack:\n") == 1
        source = source.replace("\nack:\n", "\nack:\n    nop [7]\n")
    programs = assemble(source)
    m = Mimic()
    node = CanNode(Host(ModelBus(m, pads=lambda: 3)), programs, 0, 1,
                   clk_hz=24_000_000, bitrate=24_000_000 / bit)
    return programs["can_rx"], m, node


def prepare(out, image, late):
    p, m, _ = load(late)
    sm = m.sm[1]
    assert m.imem[1][:len(p.instructions)] == p.instructions
    image(out, m, sm)
    print(f"localparam [31:0] POLY = 32'h{m.crc_poly[0]:x}, RES = 32'h{m.crc_res[0]:x};", file=out)
    start = p.labels["last"] + 2
    drive = p.labels["ack"] + int(late)
    on, width = span(p, start, drive), span(p, drive, drive + 1)
    assert on.ways == width.ways == 1 and on.times == {10 if late else 2} and width.times == {8}
    print(f"CAN delimiter to drive {on.most} ticks, drive to release {width.most} ticks")
    if late:
        assert tick_date(3*256, 0, on.most) - 4 == 29
    else:
        walk(on.most, width.most)


def tick_date(d, phase, n, edge=None):
    """Pad observation after tick n, in clocks from the raw sample.

    d and phase are in 1/256 clock. edge is when synchronized RXD falls.
    A coincident tick still executes before EDGESYNC changes the schedule.
    """
    dates = [2 + (phase + j*d) // 256 for j in range(n + 1)]
    if edge is None or edge >= dates[n]:
        return dates[n] + 1
    j = max(k for k, date in enumerate(dates) if date <= edge)
    half = (d // 256 + 1) // 2
    return edge + half + (n - j - 1)*d // 256 + 1


def bounds(d, n):
    """Every initial fraction and every gap where the one edge could land."""
    half = (d // 256 + 1) // 2
    ages = set()
    for phase in range(256):
        dates = [2 + (phase + j*d) // 256 for j in range(n + 1)]
        ages.add(dates[-1] + 1)
        for j in range(n):
            first = max(3, dates[j])
            last = dates[j+1] - 1
            if first > last:
                continue
            # Between ticks a one-clock shift of the edge moves the next
            # tick by one clock. The two endpoints exhaust the extrema.
            tail = half + (n - j - 1)*d // 256 + 1
            ages.update((first + tail, last + tail))
    return min(ages), max(ages)


def walk(on, width):
    # Increasing the integer divider by two adds 2*n clocks without
    # retiming, 2*n-1 to either retimed extremum. The first gap can be
    # empty at divider one, so also check the next odd representative.
    for whole in (1, 2, 3, 6, 12):
        for frac in range(256):
            d = whole*256 + frac
            h = (whole + 1) // 2
            for n in (on, on + width):
                lo, hi = bounds(d, n)
                # In the earliest case a falling edge lands on a tick.
                # Each side of the resynchronization rounds separately.
                split = min(j*d // 256 + (n-1-j)*d // 256 for j in range(1, n))
                assert lo == 3 + h + split
                assert hi == 2 + h + (n*d + 255) // 256
            if not frac:
                print(f"d={whole}: drive {bounds(d, on)}, release {bounds(d, on+width)}")


def check_slot():
    start = time.monotonic()
    result = subprocess.run(["z3", str(HERE / "can_slot.smt2")], check=True,
                            stdout=subprocess.PIPE, text=True)
    # A feasible schedule, followed by no violating schedule.
    assert result.stdout.split() == ["sat", "unsat"], result.stdout
    print(f"  can_slot PASS in {time.monotonic() - start:.2f} s", flush=True)
