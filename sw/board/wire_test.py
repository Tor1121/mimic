"""Do the SPI wires between the host and the chip carry every bit?

    >>> import pico_fpga, wire_test
    >>> wire_test.run(pico_fpga.connect, "wires side by side, one ground")

Prints one row of a table for each SPI speed. Change the wiring, run it again
with another label, and the rows can be compared: that is the whole test.

Why it exists. On the first session with a real board (December 8, 2026;
flow/fpga/de10_standard/README.md, "On the board") the data wire lay beside
the clock wire, and each edge of the data put a spike on the clock. Values
with few changes of level were written right and values with many were not,
at any speed. This script counts exactly that, so that a cure (a second
ground wire, wires apart, a resistor in the data wire, a filter in the
chip) can be told from a guess.

What a row counts, out of how many:

  identity   the identity register read: nothing is written, so only the
             command byte and the answer are on the wires
  few        the two values of that session that came back right
             (few changes of level), written and read back
  many       the two that did not (many changes of level)
  random     random values, the same ones in every run

A value is written to machine 0's clock divider, which keeps its upper 24
bits and does nothing while the machine is stopped; what was there before is
put back at the end.

`host` only has to be a `mimic.host.Host`: the same function runs on the
reference model on a PC (`mimic.sim.Sim(spi=True).host`). Runs on
MicroPython.
"""
from mimic import regs as R

FEW = (0x00010000, 0xFFFFFF00)
MANY = (0x12345600, 0xA5A5A500)
KINDS = ("identity", "few", "many", "random")


def _values(n, seed):
    """n numbers, the same for the same seed on any Python."""
    x = seed
    for _ in range(n):
        x = (x * 1103515245 + 12345) & 0xFFFFFFFF
        yield ((x >> 8) ^ (x << 13)) & 0xFFFFFF00


def count(host, n=600, seed=1):
    """Run the test once on the wires as they are.

    Returns {kind: (wrong, tried)} and a list of up to four examples
    (kind, written, read back) of what went wrong.
    """
    bus = host.bus
    reg = R.sm_reg(0, R.SM_CLKDIV)
    wrong = dict((k, 0) for k in KINDS)
    tried = dict((k, 0) for k in KINDS)
    examples = []
    before = bus.read(reg)

    def note(kind, written, got):
        tried[kind] += 1
        if got != written:
            wrong[kind] += 1
            if len(examples) < 4:
                examples.append((kind, written, got))

    def write_read(kind, value):
        bus.write(reg, value)
        note(kind, value, bus.read(reg))

    for _ in range(max(1, n // 6)):
        note("identity", R.ID_VALUE, bus.read(R.ID))
    for _ in range(max(1, n // 12)):
        for value in FEW:
            write_read("few", value)
        for value in MANY:
            write_read("many", value)
    for value in _values(n, seed):
        write_read("random", value)

    bus.write(reg, before)
    return dict((k, (wrong[k], tried[k])) for k in KINDS), examples


def header():
    return ("| Wiring | SPI clock | " + " | ".join("%s wrong" % k for k in KINDS) + " |\n"
            "| --- | --- | " + " | ".join("---" for _ in KINDS) + " |")


def row(label, spi_hz, counts):
    speed = "%g MHz" % (spi_hz / 1e6) if spi_hz >= 1000000 else "%g kHz" % (spi_hz / 1e3)
    return "| %s | %s | %s |" % (label, speed, " | ".join("%d of %d" % counts[k] for k in KINDS))


def run(connect, label, speeds=(100000, 1000000, 3000000), n=600, log=print):
    """One row for each SPI speed. `connect(spi_hz=...)` returns a Host: on
    the FPGA board that is `pico_fpga.connect` (3 MHz is its limit, an eighth
    of the 24 MHz clock). Returns True if nothing was wrong at any speed."""
    clean = True
    log(header())
    for spi_hz in speeds:
        counts, examples = count(connect(spi_hz=spi_hz), n)
        log(row(label, spi_hz, counts))
        for kind, written, got in examples:
            log("    %s: %s 0x%08x, read 0x%08x" % (kind, "expected" if kind == "identity" else "wrote", written, got))
        clean = clean and not any(counts[k][0] for k in KINDS)
    return clean
