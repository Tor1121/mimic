"""The chip talks to somebody else: the Pico's own UART and I2C.

    >>> import pico_fpga, peer_demo
    >>> host = pico_fpga.connect()
    >>> peer_demo.run(host)

In the self-test and in talk_demo the chip is at both ends of every wire,
and both ends are this project's programs. Here the other end is hardware
that nobody on this project made: the UART and the I2C controller inside
the Pico's RP2040, driven by MicroPython's own `machine.UART` and
`machine.I2C`. The Pico is still also the chip's host over SPI; it plays
both parts because it is what is on the desk.

  UART   the chip sends twelve bytes, the Pico's UART receives them; the
         Pico's UART sends sixteen, the chip receives them. At 9,600 and
         at 115,200 bits a second.
  I2C    the chip is a device with an address (0x42 unless told
         otherwise). The Pico's controller looks for devices and finds
         that one; writes four bytes to it; reads four from it; reads a
         register from it the way a sensor is read (a byte written, a new
         START, two bytes read); reads when nothing is queued; and calls
         the address next to ours, which nobody answers. At 100 and at
         400 kHz.

Wiring, besides the SPI wires of pico_fpga.py (all 3.3 V):

    Pico GP5 (pin 7, UART1 RX)   header pin 13, GPIO[10]   chip pad 0: the chip sends here
    Pico GP4 (pin 6, UART1 TX)   header pin 14, GPIO[11]   chip pad 1: the chip listens here
    Pico GP6 (pin 9, I2C1 SDA)   header pin 17, GPIO[14]   chip pad 4
    Pico GP7 (pin 10, I2C1 SCL)  header pin 18, GPIO[15]   chip pad 5
    2.2 kOhm from header pin 17 to 3.3 V (header pin 29), and the same from pin 18

I2C needs the two resistors: nobody on an I2C bus drives a wire high. Each
part can be run alone, `peer_demo.run(host, parts=("uart",))`, with only
its wires in place.

Every line it prints ends in "correct" or says what was wrong; the result
is True if every line was correct. The first lines name the files on the
board by their SHA-256 (witness.py), so that the printout can be kept as a
record of the run.

Ran on a DE10-Standard on December 11 and 13, 2026, every line correct
(flow/fpga/de10_standard/README.md, "On the board").
sw/tests/test_peer_demo.py runs it on the
reference model against a UART and an I2C controller written for the
test, with every register access as slow as a Pico makes it.
"""
import time

from mimic import regs as R
from mimic.drivers.i2c_target import I2CTarget
from mimic.host import SMConfig

import programs
import witness

TX, RX = 0, 1                        # chip pads of the UART
SDA = 4                              # chip pad of SDA; SCL is the next one
ADDRESS = 0x42
FILES = ("peer_demo.py", "programs.py", "pico_fpga.py", "witness.py", "mimic/host.py", "mimic/spi.py",
         "mimic/drivers/i2c_target.py")

_sleep_ms = getattr(time, "sleep_ms", None) or (lambda ms: time.sleep(ms / 1000))    # MicroPython, or not


def pico_uart(baud):
    """The Pico's second UART on GP4 (TX) and GP5 (RX)."""
    from machine import UART, Pin
    return UART(1, baudrate=baud, tx=Pin(4), rx=Pin(5), bits=8, parity=None, stop=1)


def pico_i2c(freq):
    """The Pico's second I2C controller on GP6 (SDA) and GP7 (SCL)."""
    from machine import I2C, Pin
    return I2C(1, sda=Pin(6), scl=Pin(7), freq=freq)


def hexs(data):
    return " ".join("%02x" % b for b in data) if data else "nothing"


def uart(host, log, baud, port, clk_hz, timeout=2000):
    """One speed, both ways. `port`: something with write(), any() and
    read() as machine.UART has them."""
    host.clear()
    tx, rx = programs.uart_tx, programs.uart_rx
    host.load_program(tx, 0)
    host.load_program(rx, 1)
    div = clk_hz / (8 * baud)                        # both programs take eight ticks for a bit
    c = SMConfig.for_program(tx)
    c.set_out_shift(True, False, 32).set_out_pins(TX, 1).set_sideset_pins(TX)
    c.set_clkdiv(div).set_host_width(8)
    host.sm_init(0, c)
    host.sm_set_pins(0, 1 << TX, 1 << TX)            # the line rests high
    host.sm_set_pindirs(0, 1 << TX, 1 << TX)
    c = SMConfig.for_program(rx)
    c.set_in_pins(RX).set_jmp_pin(RX).set_in_shift(True, False, 32)
    c.set_clkdiv(div).set_host_width(8, rx_top=True)
    host.sm_init(1, c)
    byte_ms = 10000 // baud + 1                      # one byte with its start and stop bit, rounded up
    _sleep_ms(2 * byte_ms)                           # both lines have been high for a byte's time
    port.read()                                      # whatever the Pico's UART made of the line being set up
    host.enable_in_sync(0b11)
    ok = True

    sent = bytes([0x00, 0xFF, 0x55, 0xAA]) + b"Hi Pico!"
    for b in sent:
        host.put_blocking(0, b)
    _sleep_ms((len(sent) + 2) * byte_ms)
    got = port.read() or b""
    if bytes(got) == sent:
        log("UART %d: the chip sent %d bytes, the Pico's UART received them: correct" % (baud, len(sent)))
    else:
        log("UART %d: the chip sent %s, the Pico's UART received %s" % (baud, hexs(sent), hexs(got)))
        ok = False

    sent, got = bytes(range(0x41, 0x51)), bytearray()     # "ABCDEFGHIJKLMNOP"
    try:
        for i in range(0, len(sent), 4):             # four at a time: what the chip's FIFO holds
            port.write(sent[i:i + 4])
            for _ in range(4):
                got.append(host.get_blocking(1, timeout=timeout))
    except TimeoutError:
        pass
    flags = host.bus.read(R.IRQ)
    if bytes(got) == sent and not flags:
        log("UART %d: the Pico's UART sent %d bytes, the chip received them: correct" % (baud, len(sent)))
    else:
        log("UART %d: the Pico's UART sent %s, the chip received %s%s"
            % (baud, hexs(sent), hexs(got), ", and a stop bit was missing" if flags else ""))
        ok = False
    host.set_enabled(0b11, False)
    return ok


def i2c(host, log, freq, port, address=ADDRESS, look=True):
    """One speed. `port`: something with scan(), writeto(), readfrom() and
    readfrom_mem() as machine.I2C has them. look: also ask every address
    who is there (slow on the model, so the test does it once)."""
    host.clear()
    progs = {"i2c_watch": programs.i2c_watch, "i2c_target": programs.i2c_target, "i2c_answer": programs.i2c_answer}
    target = I2CTarget(host, progs, SDA, address)
    name = "I2C %d kHz" % (freq // 1000)
    ok = True

    def say(what, good, wrong):
        nonlocal ok
        if good:
            log("%s: %s: correct" % (name, what))
        else:
            log("%s: %s" % (name, wrong))
            ok = False

    if look:
        found = list(port.scan())
        say("the Pico finds one device, at 0x%02x" % address, found == [address],
            "the Pico finds devices at %s, expected one at 0x%02x" % ([hex(a) for a in found] or "no address", address))
        _sleep_ms(1)
        target.received()                            # (asking is an empty write, or a read of one byte: either is over)
        target.stopped()

    sent = bytes([0x12, 0x00, 0xFF, 0xA5])
    try:
        port.writeto(address, sent)
        _sleep_ms(1)
        got, stop = target.received(), target.stopped()
        say("the Pico wrote %d bytes, the chip has them" % len(sent), got == sent and stop,
            "the Pico wrote %s, the chip has %s%s" % (hexs(sent), hexs(got), "" if stop else " and saw no STOP"))
    except OSError:
        say("", False, "the Pico wrote to 0x%02x and nobody acknowledged" % address)

    back = bytes([0x81, 0x7E, 0x00, 0x3C])
    target.queue(back)
    try:
        got = bytes(port.readfrom(address, len(back)))
        say("the Pico read %d bytes that the chip had ready" % len(back), got == back,
            "the chip had %s ready, the Pico read %s" % (hexs(back), hexs(got)))
    except OSError:
        say("", False, "the Pico read from 0x%02x and nobody acknowledged" % address)

    back = bytes([0xC0, 0x01])
    target.queue(back)
    try:
        got = bytes(port.readfrom_mem(address, 0x10, len(back)))
        _sleep_ms(1)
        register = target.received()
        say("the Pico read register 0x10 as from a sensor", got == back and register == b"\x10",
            "register read: the chip was asked for %s and had %s ready, the Pico read %s"
            % (hexs(register), hexs(back), hexs(got)))
    except OSError:
        say("", False, "the Pico read a register of 0x%02x and nobody acknowledged" % address)

    try:
        got = bytes(port.readfrom(address, 1))
        say("with nothing ready the Pico reads ff", got == b"\xff", "with nothing ready the Pico read %s" % hexs(got))
    except OSError:
        say("", False, "the Pico read from 0x%02x and nobody acknowledged" % address)

    try:
        port.writeto(address + 1, b"\x00")
        say("", False, "somebody acknowledged address 0x%02x, which is not ours" % (address + 1))
    except OSError:
        say("nobody answers at 0x%02x" % (address + 1), True, "")
    _sleep_ms(1)
    target.received()
    host.set_enabled(0b0111, False)
    return ok


def run(host, log=print, clk_hz=24000000, parts=("uart", "i2c"), uart_port=pico_uart, i2c_port=pico_i2c,
        bauds=(9600, 115200), freqs=(100000, 400000), timeout=2000):
    """uart_port, i2c_port: called with a speed, they return the port. The
    test puts its own in their place. timeout: how many times the script
    asks the chip for a byte before it says that none came."""
    log("peer_demo: the chip at %d Hz against the Pico's own UART and I2C" % clk_hz)
    witness.files(FILES, log)
    ok = True
    if "uart" in parts:
        for baud in bauds:
            ok = uart(host, log, baud, uart_port(baud), clk_hz, timeout) and ok
    if "i2c" in parts:
        for k, freq in enumerate(freqs):
            ok = i2c(host, log, freq, i2c_port(freq), look=k == 0) and ok
    host.clear()
    return ok
