"""The chip as its own logic analyser: nothing to wire beyond the self-test.

    >>> import pico_fpga, la_demo
    >>> host = pico_fpga.connect()
    >>> la_demo.run(host)

Machine 3 sends eight bytes as a UART on one pad. Machine 0 records that
pad, a sample every eight clocks, starting at the first start bit; machines
1 and 2 lengthen its queue (896 samples). The chip's loopback is the wire
between them. The script then decodes the UART from the samples, with code
of its own that knows nothing of the chip, prints each byte with its
waveform, and reports whether it read what was sent.

    la_demo.run(host, save="la.vcd")

also writes the recording as a VCD file on the board. Copy it to a computer
(`mpremote cp :la.vcd .`) and open it in PulseView, GTKWave or Surfer.

    samples = la_demo.record(host, pin=5, trigger="rising")

records any pad the same way and returns the samples: for a signal you
bring to the chip on a wire. docs/logic-analyser.md has the limits.

Ran on the FPGA board on December 8, 2026 and read back what was sent
(flow/fpga/de10_standard/README.md, "On the board"). It also runs on the
reference model, under MicroPython against the recorded traffic, and
through the pins of the simulated FPGA wrapper (sw/tests/test_board.py,
flow/fpga/de10_standard/sim).
"""
from mimic import regs as R
from mimic.drivers.logic_analyser import LogicAnalyser, to_vcd
from mimic.host import SMConfig

import programs

PIN = 4                      # any pad: the loopback is inside the chip
TEXT = b"Hi Mimic"           # eight bytes: what a UART machine's two FIFOs hold as one
TICK = 8                     # clocks per tick of the UART machine; a bit is eight ticks
PER_BIT = 8                  # samples per bit: the analyser samples once a tick


def record(host, pin=PIN, pins=1, trigger=None, trigger_pin=None, div=1, relays=2, sm=0,
           before=None, timeout=10000):
    """Record `pins` pads from `pin` on, a sample every `div` clocks, and
    return the samples (None if the queue never filled: no trigger).
    `before`: called once the analyser is armed, to start what it should see."""
    la = LogicAnalyser(host, pin, pins, sm=sm, relays=relays, div=div)
    la.arm(trigger, pin if trigger_pin is None else trigger_pin)
    if before is not None:
        before()
    for _ in range(timeout):
        if la.done():
            return la.read()
    la.stop()
    return None


def decode_uart(samples, per_bit):
    """Bytes of an 8N1 line that idles high, from one-bit samples. Each bit
    is read in its middle. Returns (byte, index of its start bit) pairs."""
    out = []
    i, n = 0, len(samples)
    while i < n:
        if samples[i] == 0 and (i == 0 or samples[i - 1] == 1):       # a start bit begins
            mid = i + per_bit // 2
            if mid + 9 * per_bit >= n:
                break
            byte = 0
            for b in range(8):
                byte |= samples[mid + (b + 1) * per_bit] << b
            if samples[mid] == 0 and samples[mid + 9 * per_bit] == 1:  # start low, stop high
                out.append((byte, i))
                i = mid + 9 * per_bit
                continue
        i += 1
    return out


def draw(samples, start, per_bit):
    """Ten bits from `start` on, two characters a bit: _ low, - high."""
    half = per_bit // 2
    return "".join("-" if samples[start + k * half + half // 2] else "_" for k in range(20))


def run(host, log=print, save=None, clk_hz=24000000, timeout=10000):
    bus = host.bus
    tx = programs.uart_tx
    host.clear()                                     # whatever ran before this
    bus.write(R.SYSCFG, 1)                           # internal loopback
    host.load_program(tx, 3)
    c = SMConfig.for_program(tx)
    c.set_out_shift(True, False, 32).set_out_pins(PIN, 1).set_sideset_pins(PIN)
    c.set_clkdiv(TICK).set_host_width(8).set_fifo_join("tx")
    host.sm_init(3, c)
    host.sm_set_pins(3, 1 << PIN, 1 << PIN)          # the line rests high
    host.sm_set_pindirs(3, 1 << PIN, 1 << PIN)
    for byte in TEXT:                                # all eight wait in the FIFO: the machine is not running yet
        host.put(3, byte)

    samples = record(host, PIN, 1, "falling", div=TICK, before=lambda: host.set_enabled(1 << 3),
                     timeout=timeout)
    host.set_enabled(0xF, False)
    bus.write(R.SYSCFG, 0)
    if samples is None:
        log("the recording never started: no falling edge seen on pad %d" % PIN)
        return False

    log("%d samples of pad %d, one every %d clocks, from the first falling edge" % (len(samples), PIN, TICK))
    samples = [1] + samples                          # the line as it was before the edge
    found = decode_uart(samples, PER_BIT)
    log("start 0 1 2 3 4 5 6 7 stop")
    for byte, at in found:
        log("%s   0x%02x %s" % (draw(samples, at, PER_BIT), byte, repr(chr(byte))))
    got = bytes(b for b, _ in found)
    if save:
        with open(save, "w") as f:
            f.write(to_vcd(samples[1:], 1, period_ns=round(TICK * 1e9 / clk_hz), names={PIN: "uart"}, first_pin=PIN))
        log("written to %s (a UART at %d baud)" % (save, clk_hz // (TICK * 8)))
    if got != TEXT:
        log("sent %r, the recording reads %r" % (TEXT, got))
        return False
    log("the recording reads %r: what was sent" % got)
    return True
