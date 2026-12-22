"""Shared by the Pico and the rehearsal. One byte per target tick, bit 7 is sync."""
import gc
import json

from mimic import regs as R
from mimic.host import SMConfig
from mimic.spi import SpiBus

DIV = 1200
SYNC = 128


def setup(host, row, div=DIV):
    """SM0 owns the original words at zero. Keep helpers clear of it
    even on Mimic, except for one shared, identical marker instruction.
    """
    host.clear()
    if row["name"] == "library/address_match":
        host.pin_match({1: 1})
    if row.get("crc"):
        host.crc_config(0, 16, 0x1021, init_ones=True, send_inverted=True)
        host.crc_config(1, 16, 0x8005)
    if "coder" in row:
        # Give the receive coder an idle reset even between two live
        # pairs. At this point SM0 has IN base 0 and zero output latches.
        host.sm_set_pindirs(0, 3, 3)
        host.sm_set_pindirs(0, 0, 3)
        host.coder_config(**row["coder"])
    host.bus.write(R.PAD_OE_INV, row["invert"])
    host.bus.write(R.PAD_OUT_INV, row["flip"])
    mask = 0
    for sm, part in enumerate(row["machines"]):
        words, offset, pc, config, init, tx = part
        host.load_program(words, sm, offset)
        if isinstance(host.bus, SpiBus) and host.read_program(sm, len(words), offset) != words:
            raise OSError("%s SM%d SPI readback" % (row["name"], sm))
        host.sm_init(sm, SMConfig())
        # RESTART leaves X, Y and the data in OSR alone. Clear them with
        # side-set and auto-pull off, then reset the shift counters.
        for instr in (0xe020, 0xe040, 0xa0e3):  # set x,0 / set y,0 / mov osr,null
            host.sm_exec(sm, instr)
        host.sm_restart(1 << sm)
        for instr in init:
            host.sm_exec(sm, instr)
        host.sm_exec(sm, pc)
        cfg = SMConfig()
        cfg.execctrl, cfg.shiftctrl, cfg.pinctrl, cfg.extctrl, cfg.wdt_limit = config
        cfg.set_clkdiv_int_frac(div)
        host.sm_set_config(sm, cfg)
        for word in tx:
            host.put(sm, word)
        mask |= 1 << sm
    # Use the marker machine for SETs so SM0's prepared ISR and OSR survive.
    host.sm_set_pins(1, row["initial"] | row["flip"], 255)
    host.sm_set_pindirs(1, row["drive"] | SYNC, 255)
    host.bus.write(R.IRQ_FORCE, row["irq"])
    return mask


def collect(host, row, capture, div=DIV):
    try:
        mask = setup(host, row, div)
        samples = capture(host, mask, row)
        host.set_enabled(mask, False)
        if len(samples) != row["ticks"]:
            raise ValueError("short recording")
        rx = []
        while not host.rx_empty(0):
            if len(rx) == 8:
                raise ValueError("RX never empty")
            rx.append(host.get(0))
        return samples, rx, host.bus.read(R.IRQ) & row["flags"]
    finally:
        host.clear()
        if row["crc"]:
            # A stopped transfer can leave the virtual CRC enable latch set.
            # Its owner here is always SM0. Clear it before choosing a new seed.
            host.sm_set_config(0, SMConfig().set_set_pins(24, 3).set_crc())
            host.sm_exec(0, 0xe000)
            host.sm_set_config(0, SMConfig())


def difference(left, right):
    """First differing level, including missing/extra changes and the tail."""
    a, b = left[0], right[0]
    for tick in range(min(len(a), len(b))):
        if (a[tick] & b[tick] & SYNC) == 0:
            return "lost sync at tick %d" % tick
        if a[tick] != b[tick]:
            return "tick %d pins %02x vs %02x (xor %02x)" % (
                tick, a[tick] & 127, b[tick] & 127, a[tick] ^ b[tick])
    if len(a) != len(b):
        return "tick %d recording ended" % min(len(a), len(b))
    for i in range(min(len(left[1]), len(right[1]))):
        if left[1][i] != right[1][i]:
            return "RX[%d] %08x vs %08x" % (i, left[1][i], right[1][i])
    if len(left[1]) != len(right[1]):
        return "RX length %d vs %d" % (len(left[1]), len(right[1]))
    if left[2] != right[2]:
        return "IRQ %02x vs %02x" % (left[2], right[2])
    return None


def run(path, measure, say=print, expected_count=145):
    failures = count = 0
    with open(path) as stream:
        for line in stream:
            gc.collect()
            row = json.loads(line)
            expected = (bytes.fromhex(row["pins"]), row["rx"], row["irq_end"])
            if row["local"]:
                first, label = expected, "model/FPGA"
            else:
                first, label = measure(row, True), "Pico/FPGA"
            second = measure(row, False)
            error = difference(first, second)
            if not error and not row["local"]:
                # Two disconnected probes or two stuck machines mustn't pass.
                error = difference(expected, first)
                label = "model/Pico"
            count += 1
            failures += int(bool(error))
            say("%s %s" % (row["name"], (label + " " + error) if error else "same"))
            del row, expected, first, second
    if count != expected_count:
        raise ValueError("expected %d programs, got %d" % (expected_count, count))
    say("%d program%s, %d different" % (count, "" if count == 1 else "s", failures))
    return failures
