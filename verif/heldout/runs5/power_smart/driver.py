"""PowerSmart using the direct register bus of the store-equipped Sim."""
from pathlib import Path

from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.sim import Sim


TX_HZ = 40_000
RX_HZ = 160_000
DRAIN = 256
_PERIOD = 2048
_CONTROLS = ("Unknown", "Down", "Up", "Stop")
_SOURCE = Path(__file__).with_name("power_smart.pio").read_text(encoding="utf-8")


def _programs(host, fault=None):
    if host.store_banks() != 0:
        raise RuntimeError("unexpected STORE_BANK selection")
    host.pio_compat(outputs=False)
    source = _SOURCE
    if fault:
        old, new = fault
        if source.count(old) != 1:
            raise ValueError("ambiguous mutation")
        source = source.replace(old, new)
    return assemble(source)


def _config(program):
    cfg = SMConfig.for_program(program)
    cfg.set_clkdiv_int_frac(1, 0)
    cfg.set_in_shift(False, False, 32)
    cfg.set_out_shift(True, False, 32)
    return cfg


def send(value, wrong=False):
    """Send eight copies of an Up command. The only TX FIFO input is id."""
    if not 1 <= value <= 63:
        raise ValueError("id must be in 1..63")
    sim = Sim()
    host = sim.host
    progs = _programs(host, ("jmp y-- checked", "nop") if wrong else None)
    for sm, name in enumerate(("compose", "modulate")):
        prog = progs[name]
        cfg = _config(prog)
        if sm == 1:
            cfg.set_tx_link().set_out_shift(False, True, 32)
            cfg.set_set_pins(0, 1).set_out_pins(0, 1)
        host.load_program(prog, sm)
        host.sm_init(sm, cfg)
    host.put(0, value)
    host.enable_in_sync(3)
    # First MOV PINS at tick 25, then 512 bits at 18 ticks, then low.
    sim.run(25 + 512 * 18 + TX_HZ // 20)
    return sim


def arm(sim, wrong=False):
    """Load a fresh chip with the input held low throughout setup."""
    host = sim.host
    fault = ("checksum:\n    set x, 10", "checksum:\n    set x, 11")
    progs = _programs(host, fault if wrong else None)
    for sm, name in enumerate(("windows", "manchester", "verify", "fields")):
        prog = progs[name]
        cfg = _config(prog)
        if sm:
            cfg.set_tx_link()
        if sm == 0:
            cfg.set_jmp_pin(0).set_in_pins(0)
            cfg.set_watchdog_ticks(prog.public["timeout"], 40)
        elif sm == 1:
            cfg.set_jmp_pin(21)  # IRQ5
        elif sm == 2:
            cfg.set_jmp_pin(20)  # IRQ4
        host.load_program(prog, sm)
        host.sm_init(sm, cfg, initial_pc=prog.public.get("hunt", 0))
    host.enable_in_sync(15)
    sim.run(24)  # consume startup reset tokens and settle in the idle loops


def _drain_four(sim, words):
    """Four two-clock slots on the direct register bus, filled or idle."""
    host = sim.host
    for _ in range(4):
        if host.rx_empty(3):
            sim.run(1)
        else:
            words.append(host.get(3))


def receive(sim, cycles):
    """Drain whole numeric fields. Only their names and enum spelling are host-side."""
    words = []
    periods, tail = divmod(cycles, _PERIOD)
    for _ in range(periods):
        sim.run(_PERIOD - 8)
        _drain_four(sim, words)
    sim.run(tail + DRAIN - 8)
    _drain_four(sim, words)
    readings = []
    for i in range(0, len(words), 4):
        channel, data, identifier, button = words[i:i + 4]
        readings.append(dict(model="PowerSmart-Remote", id=identifier,
                             channel=channel, data=data, button=button,
                             control=_CONTROLS[button], mic="CHECKSUM"))
    return readings
