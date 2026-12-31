"""Regency fan on Mimic. Only SM3's decoded output goes to the RX host."""
from pathlib import Path

from mimic.asm import assemble, assemble_one
from mimic.host import SMConfig
from mimic.sim import Sim

TX_HZ = 250_000
RX_HZ = 80_000
SERVICE = 512
DRAIN = 4 * SERVICE

_SOURCE = Path(__file__).with_name("regency_fan.pio").read_text(encoding="utf-8")


def _programs(host, fault=None):
    if host.store_banks() != 0:
        raise RuntimeError("unexpected store bank selection")
    host.pio_compat(outputs=False)
    programs = assemble(_SOURCE)
    if fault:
        machine, label, replacement = fault
        prog = programs[machine]
        word = assemble_one(".program substitute\n    " + replacement).instructions[0]
        prog.instructions[prog.public[label]] = word
    return programs


def _config(program, sm):
    cfg = SMConfig.for_program(program).set_clkdiv_int_frac(1)
    cfg.set_tx_link(sm != 0)
    cfg.set_out_shift(True, False, 32)
    return cfg


def send(value, wrong=False):
    """Transmit speed 5 to logical channel value. Keep setup and all idle clocks."""
    if not 1 <= value <= 15:
        raise ValueError("channel must be in 1..15")
    sim = Sim(store=True)
    host = sim.host
    fault = ("packet", "payload", "set x, 4") if wrong else None
    programs = _programs(host, fault)
    for sm, name in enumerate(("packet", "pulses")):
        prog = programs[name]
        cfg = _config(prog, sm).set_in_shift(False, False, 32)
        if sm == 1:
            cfg.set_set_pins(0, 1)
        host.load_program(prog, sm)
        host.sm_init(sm, cfg)
    host.put(0, value)
    host.enable_in_sync(3)
    # Both paths finish on the same clock. The PIO holds low indefinitely.
    sim.run(38 + 20 * 389 + 244 + 12_500)
    return sim


def arm(sim, wrong=False):
    """Configure a fresh chip while the input is idle low."""
    host = sim.host
    fault = ("fields", "decode_channel", "mov osr, x") if wrong else None
    programs = _programs(host, fault)
    for sm, name in enumerate(("capture", "check_sum", "ranges", "fields")):
        prog = programs[name]
        cfg = _config(prog, sm).set_in_shift(True, False, 32)
        if sm == 0:
            cfg.set_in_pins(0).set_jmp_pin(0)
            cfg.set_watchdog_ticks(prog.public["gap"], 636)
        if sm == 1:
            cfg.set_out_shift(True, False, 28)
        host.load_program(prog, sm)
        host.sm_init(sm, cfg)
    host.enable_in_sync(15)
    sim.run(4)  # enter WAIT before even a recording starting high


def _reading(value, command, channel):
    """Format already validated fields. No host extraction or integrity logic."""
    result = {"model": "Regency-Remote", "channel": channel, "mic": "CHECKSUM"}
    if command == 1:
        result.update(command="fan_speed", value="stop")
    elif command == 2:
        result.update(command="fan_speed", value=f"speed {value}")
    elif command == 4:
        result.update(command="light_intensity", value=f"{value} %")
    elif command == 5:
        result.update(command="light_delay", value=("off", "on")[value])
    elif command == 6:
        result.update(command="fan_direction", value={7: "clockwise", 131: "counter-clockwise"}[value])
    return result


def _service(sim, readings):
    # Always seven direct bus clocks including padding. Never pop a partial
    # tuple. The only consumer of this FIFO is the host.
    host = sim.host
    if host.rx_level(3) < 3:
        sim.run(6)
        return
    fields = []
    for _ in range(3):
        if host.rx_empty(3):
            raise RuntimeError("decoded FIFO lost a reserved field")
        fields.append(host.get(3))
    readings.append(_reading(*fields))


def receive(sim, cycles):
    """Run exactly cycles + DRAIN clocks on the standard Sim register bus."""
    readings = []
    blocks, tail = divmod(cycles, SERVICE)
    for _ in range(blocks):
        sim.run(SERVICE - 7)
        _service(sim, readings)
    sim.run(tail)
    for _ in range(DRAIN // SERVICE):
        sim.run(SERVICE - 7)
        _service(sim, readings)
    return readings
