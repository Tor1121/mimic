"""Martec-MPLCD on the store-equipped Sim, direct host bus."""
from pathlib import Path

from mimic import regs
from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.sim import Sim

TX_HZ = 250_000
RX_HZ = 200_000
DRAIN = 4096
POLL = 1024

_SOURCE = Path(__file__).with_name("martec_mplcd.pio").read_text(encoding="utf8")
_SPEED = ("off", "high", "medium", "low")


def _configure(host, names, fault):
    source = _SOURCE
    if fault:
        old, new = fault
        source = source.replace(old, new)
    programs = assemble(source)
    if host.store_banks() != 0:
        raise RuntimeError("expected lower half for all store users")
    for index, name in enumerate(names):
        program = programs[name]
        config = SMConfig.for_program(program)
        config.set_clkdiv_int_frac(1)
        config.set_in_shift(False, False, 32)
        config.set_out_shift(False, False, 17 if index == 1 else 32)
        if index in (1, 2):
            config.set_tx_link()
        if name == "emit_pwm":
            config.set_set_pins(0, 1)
        elif name == "sample_pwm":
            config.set_jmp_pin(0)
            config.set_watchdog_ticks(program.public["boundary"], 81)
        elif name == "validate":
            config.set_jmp_pin(20)
        elif name == "compare":
            host.store_page(0, program)
            host.store_page(1, programs["unpack_fields"])
            config.set_set_pins(27, 5).set_wrap(0, 31).set_jmp_pin(21)
            config.extctrl |= 1 << regs.EXTCTRL_PAGES_LSB
        elif name == "burst_reset":
            config.set_watchdog_ticks(program.public["reset_burst"], 1999)
        host.load_program(program, index)
        host.sm_init(index, config)


def send(value, wrong=False):
    """Send a fan command with logical ID value, dimmer 25, medium speed."""
    if not 1 <= value <= 15:
        raise ValueError("ID must be in 1..15")
    sim = Sim(store=True)
    host = sim.host
    fault = ("mov y, !null          ; TX fault site", "mov y, null")
    _configure(host, ("build_fields", "append_sum", "emit_pwm"), fault if wrong else None)
    for field in (value, 42 - 25, _SPEED.index("medium")):
        host.put(0, field)
    host.enable_in_sync(0b0111)
    # Fixed bench horizon. PIO consumes 283 ticks to the first long-tail
    # row, compensating on-chip for two shorter terminal marks.
    sim.run(283 + 2 * (21 * 235 + 162) + 750 + 12_500)
    return sim


def arm(sim, wrong=False):
    """Call once during low idle, on a fresh Sim."""
    fault = ("mov osr, !x           ; RX fault site", "mov osr, x")
    names = ("sample_pwm", "validate", "compare", "burst_reset")
    _configure(sim.host, names, fault if wrong else None)
    sim.host.enable_in_sync(0b1111)
    sim.run(3)


def receive(sim, cycles):
    """Collect already separated fields. Each status/data slot costs two clocks."""
    words = []

    def read_slot():
        if sim.host.rx_empty(2):
            sim.run(1)
        else:
            words.append(sim.host.get(2))

    periods, remainder = divmod(cycles, POLL)
    for _ in range(periods):
        sim.run(POLL - 2)
        read_slot()
    sim.run(remainder)
    sim.run(DRAIN - 8)
    for _ in range(4):
        read_slot()
    return [
        dict(model="Martec-MPLCD", id=identifier, dimmer=level,
             speed=_SPEED[speed], mic="CHECKSUM")
        for speed, identifier, level in zip(*[iter(words)] * 3, strict=True)
    ]
