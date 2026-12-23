"""One IEC LISTEN + SECOND + EOI exchange, starting from reset."""
from pathlib import Path

from mimic import regs
from mimic.asm import assemble
from mimic.host import SMConfig

DEVICE = 8
CHANNEL = 1
COMMANDS = (0x20 | DEVICE, 0x60 | CHANNEL)


def programs(mutate=False):
    source = Path(__file__).with_name("iec.pio").read_text()
    if mutate:
        original = "mov osr, !osr [2]"
        assert source.count(original) == 1
        source = source.replace(original, "mov osr, osr [2]")
    return assemble(source)


def start(host, rate, value, mutate=False):
    if not 0 <= value <= 255:
        raise ValueError("IEC data must fit in a byte")
    code = programs(mutate)
    tx = SMConfig.for_program(code["controller"])
    tx.set_clkdiv(rate / 100_000).set_set_pins(0, 3).set_out_pins(0, 1)
    tx.set_in_pins(0).set_sideset_pins(1).set_out_shift(True, False, 32)
    rx = SMConfig.for_program(code["listener"])
    rx.set_clkdiv(rate / 200_000).set_in_pins(4).set_jmp_pin(5)
    rx.set_sideset_pins(4).set_in_shift(True, False, 32)
    for sm, name, cfg in ((0, "controller", tx), (1, "listener", rx)):
        host.load_program(code[name], sm)
        host.sm_init(sm, cfg)
    for byte in (*COMMANDS, value):
        host.put(0, byte)
    host.put(1, COMMANDS[0] | COMMANDS[1] << 8)
    host.enable_in_sync(3)


def result(host):
    assert host.bus.read(regs.IRQ) & 1
    assert host.rx_level(1) == 2
    return host.get(1), host.get(1) >> 24
