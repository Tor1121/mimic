"""Self-test of a Mimic chip: no external hardware, nothing to wire.

    ok = selftest.run(host)

`host` is a `mimic.host.Host` on any bus: the real chip over SPI (tt_demo.py),
or the reference model on a PC (`mimic.sim.Sim(spi=True).host`). The test
checks the identity register, writes two program memories and reads them back,
then sends bytes from a UART transmitter on machine 0 to a UART receiver on
machine 1 through the chip's internal loopback.

Runs on MicroPython: it uses pre-assembled programs (programs.py, written by
`mimic-asm -f py`) and no part of the library that needs a PC.
"""
from mimic import regs as R
from mimic.host import SMConfig

import programs

PIN = 4          # any pad: the loopback is inside the chip


def run(host, log=print, cycles_per_bit_div=4, timeout=10000):
    bus = host.bus
    ident = bus.read(R.ID)
    if ident != R.ID_VALUE:
        log("identity register reads 0x%08x, expected 0x%08x" % (ident, R.ID_VALUE))
        return False
    info = bus.read(R.DBG_CFGINFO)
    log("Mimic version %d: %d state machines, %d-word program memories"
        % (info >> 24, info & 0xFF, (info >> 16) & 0xFF))

    tx, rx = programs.uart_tx, programs.uart_rx
    host.clear()                                     # whatever ran before this
    bus.write(R.SYSCFG, 1)                           # internal loopback
    host.load_program(tx, 0)
    host.load_program(rx, 1)
    if host.read_program(0, len(tx.instructions)) != tx.instructions:
        log("program memory 0 does not read back")
        return False
    if host.read_program(1, len(rx.instructions)) != rx.instructions:
        log("program memory 1 does not read back")
        return False

    c = SMConfig.for_program(tx)
    c.set_out_shift(True, False, 32).set_out_pins(PIN, 1).set_sideset_pins(PIN)
    c.set_clkdiv(cycles_per_bit_div).set_host_width(8)
    host.sm_init(0, c)
    host.sm_set_pins(0, 1 << PIN, 1 << PIN)
    host.sm_set_pindirs(0, 1 << PIN, 1 << PIN)
    c = SMConfig.for_program(rx)
    c.set_in_pins(PIN).set_jmp_pin(PIN).set_in_shift(True, False, 32)
    c.set_clkdiv(cycles_per_bit_div).set_host_width(8, rx_top=True)
    host.sm_init(1, c)
    host.enable_in_sync(0b11)

    sent = [0x00, 0xFF, 0x55, 0xAA, 0x4D, 0x69, 0x6D, 0x63]
    got = []
    for byte in sent:
        host.put_blocking(0, byte)
        got.append(host.get_blocking(1, timeout=timeout))
    host.set_enabled(0b11, False)
    bus.write(R.SYSCFG, 0)
    if got != sent:
        log("UART loopback: sent %r, received %r" % (sent, got))
        return False
    if bus.read(R.IRQ) != 0:
        log("UART loopback: framing error flagged")
        return False
    log("UART loopback through two state machines: %d bytes, all correct" % len(sent))
    return True
