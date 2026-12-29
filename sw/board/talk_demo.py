"""Three conversations the chip has with itself: nothing to wire.

    >>> import pico_fpga, talk_demo
    >>> host = pico_fpga.connect()
    >>> talk_demo.run(host)

The self-test sends a UART through the chip's loopback. Here the machines
play both ends of three more buses, each end with the program and the
driver it would use on a real bus, and the loopback is the wire:

  SPI      a controller (machine 1) and a target (machine 0) exchange
           bytes on four pads
  DMX512   a lighting desk (machine 3) sends four levels at 250,000 bits a
           second and a receiver (machine 0) takes them
  DALI     a controller (machines 0 and 1) sets the brightness of a lamp
           (machines 2 and 3) and asks for it; the lamp answers on the
           same pad, 1,200 bits a second. The time before its answer is
           kept by the lamp's program, and "nobody answered" is timed by
           the bus as well: this script uses no clock of the host's

Each line it prints ends in "correct" or says what was wrong; the result
is True if all three were correct.

Ran on the FPGA board on December 8, 2026: all three correct
(flow/fpga/de10_standard/README.md, "On the board"). It also runs on the
reference model behind its SPI port and under MicroPython against the
recorded traffic (sw/tests/test_board.py).
"""
from mimic import regs as R
from mimic.drivers.dali import BROADCAST, OFF, QUERY_ACTUAL_LEVEL, QUERY_GEAR_PRESENT, DaliController, DaliLamp
from mimic.drivers.dmx import DmxRx, DmxTx
from mimic.drivers.spi_target import SpiTarget
from mimic.host import SMConfig

import programs

MOSI, SCK, CS, MISO = 0, 1, 2, 3     # SPI: the target wants clock and chip select next to MOSI
DMX = 4
DALI = 5
LAMP = 9                             # the lamp's short address


def spi(host, log, timeout):
    target = SpiTarget(host, 0, programs.spi_target, MOSI, MISO)
    ctl = programs.spi_mode0
    host.load_program(ctl, 1)
    c = SMConfig.for_program(ctl)
    c.set_out_shift(False, True, 8).set_in_shift(False, True, 8)
    c.set_out_pins(MOSI, 1).set_in_pins(MISO).set_sideset_pins(SCK).set_set_pins(CS, 1)
    c.set_clkdiv(4)                                  # sixteen clocks to one clock of the SPI
    host.sm_init(1, c)
    mine = (1 << MOSI) | (1 << SCK) | (1 << CS)
    host.sm_set_pins(1, 1 << CS, 1 << CS)            # chip select high
    host.sm_set_pindirs(1, mine, mine)
    host.set_enabled(1 << 1)
    for k in range(3):
        out = bytes([0x30 + k, 0xC5 ^ k, k])
        back = bytes([0x0F | k << 4, 0x80 + k, 0x7E - k])
        target.queue(back)
        host.sm_set_pins(1, 0, 1 << CS)              # low for a transfer
        got = []
        for byte in out:
            host.put_blocking(1, byte << 24)
            got.append(host.get_blocking(1, timeout=timeout) & 0xFF)
        host.sm_set_pins(1, 1 << CS, 1 << CS)
        heard = target.received()
        if bytes(got) != back or heard != out:
            log("SPI, transfer %d: the controller sent %r and read %r; the target had %r to give and took %r"
                % (k, out, bytes(got), back, heard))
            return False
    log("SPI: a controller and a target exchanged three bytes each way, three times: correct")
    return True


def dmx(host, log, clk_hz, timeout):
    levels = [10, 128, 255, 0]                       # what fits the receiver's queue with no host hurrying
    desk = DmxTx(host, 3, programs.dmx_tx, DMX, clk_hz=clk_hz)
    rx = DmxRx(host, 0, programs.dmx_rx, DMX, clk_hz=clk_hz)
    desk.send(levels)
    got = []
    for _ in range(timeout):
        got += rx.levels()
        if len(got) >= len(levels):
            break
    if got != levels:
        log("DMX512: the desk sent %r, the receiver took %r" % (levels, got))
        return False
    log("DMX512: a desk sent the levels %r and a receiver took them: correct" % levels)
    return True


def dali(host, log, clk_hz, bps, tries):
    progs = {"dali_tx": programs.dali_tx, "dali_rx": programs.dali_rx}
    div = int(clk_hz / (16 * bps) + 0.5)             # sixteen ticks a bit
    lamp = DaliLamp(host, progs, DALI, DALI, div, address=LAMP, rx_sm=2, tx_sm=3)
    bus = DaliController(host, progs, DALI, DALI, div, rx_sm=0, tx_sm=1)
    want, got = [77, 200, 0], []
    for level in want:
        if level:
            bus.level(LAMP, level)
        else:
            bus.command(BROADCAST, OFF)
        got.append(bus.query(LAMP, QUERY_ACTUAL_LEVEL, lamp.poll, tries))
    nobody = bus.query((LAMP + 1) % 64, QUERY_GEAR_PRESENT, lamp.poll, tries)
    if got != want or nobody is not None or bus.garbled or bus.sent:
        log("DALI: the lamp was set to %r and answered %r; a lamp that is not there answered %r; "
            "%d of the controller's own commands came back changed" % (want, got, nobody, bus.garbled))
        return False
    log("DALI: a controller set a lamp to 77, 200 and off, and the lamp answered %r when asked; "
        "nobody answered for a lamp that is not there: correct" % got)
    return True


def run(host, log=print, clk_hz=24000000, dali_bps=1200, timeout=10000, tries=100000):
    """clk_hz: the chip's clock. dali_bps: DALI's speed (a simulation may
    hurry it). timeout, tries: how often to look for something before
    giving up."""
    bus = host.bus
    ok = True
    for part in (lambda: spi(host, log, timeout), lambda: dmx(host, log, clk_hz, timeout),
                 lambda: dali(host, log, clk_hz, dali_bps, tries)):
        host.clear()                                 # whatever ran before this, another script or the part before
        bus.write(R.SYSCFG, 1)                       # internal loopback: every pad reads what the chip drives
        try:
            ok = part() and ok
        except TimeoutError:
            log("nothing arrived: is the loopback on?")
            ok = False
    host.set_enabled(0xF, False)
    bus.write(R.SYSCFG, 0)
    return ok
