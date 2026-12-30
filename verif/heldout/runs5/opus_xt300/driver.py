"""Opus-XT300 on the frozen Mimic direct register bus."""
from pathlib import Path

from mimic import regs
from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.sim import Sim

TX_HZ = RX_HZ = 250_000
CHANNEL = 2
MOISTURE = 47
SERVICE = 2048
DRAIN = 10_000

_SOURCE = Path(__file__).with_name("opus_xt300.pio").read_text(encoding="utf-8")


def _programs(host, mutation):
    if host.store_banks() != 0:
        raise RuntimeError("store bank selection failed")
    source = _SOURCE
    if mutation:
        old, new = mutation
        if source.count(old) != 1:
            raise ValueError("mutation site must be unique")
        source = source.replace(old, new)
    return assemble(source)


def _install(host, machine, program, config):
    config.set_clkdiv_int_frac(1)
    config.set_in_shift(False, False, 32)
    host.load_program(program, machine)
    host.sm_init(machine, config)


def send(value, wrong=False):
    """Send one soil reading and retain every clock through the end IRQ."""
    sim = Sim()
    host = sim.host
    fault = (".define bias 3", ".define bias 4")
    p = _programs(host, fault if wrong else None)
    compose, pwm = p["compose"], p["pwm"]
    c = SMConfig.for_program(compose).set_out_shift(True, False, 32)
    _install(host, 0, compose, c)
    c = SMConfig.for_program(pwm).set_out_shift(False, True, 24)
    c.set_tx_link().set_set_pins(0, 1)
    _install(host, 1, pwm, c)
    for field in (CHANNEL, MOISTURE, value + 40):
        host.put(0, field)
    host.set_enabled(3)

    # Even 48 short marks and 47 normal spaces plus the final low
    # need >24000 clocks. Poll for completion only. PIO holds low forever.
    sim.run(24_000)
    for _ in range(6000):
        if sim.bus.read(regs.IRQ) & 1:
            return sim
    raise TimeoutError("no TX completion IRQ")


def arm(sim, wrong=False):
    """Enable the four-stage RX pipeline on a fresh chip during low idle."""
    host = sim.host
    fault = ("fields:\n    mov osr, isr", "fields:\n    mov osr, !isr")
    p = _programs(host, fault if wrong else None)
    for sm, name in enumerate(("sample_pwm", "verify_sum", "bounds", "extract")):
        prog = p[name]
        c = SMConfig.for_program(prog).set_out_shift(False, False, 32)
        if sm == 0:
            c.set_jmp_pin(0).set_watchdog_ticks(prog.public["boundary"], 183)
        else:
            c.set_tx_link()
        _install(host, sm, prog, c)
    host.set_enabled(15)


def _service(sim, results):
    """Spend exactly seven direct-bus clocks, reading one complete triple if ready."""
    host = sim.host
    if host.rx_level(3) < 3:
        sim.run(6)
        return
    fields = []
    for _ in range(3):
        if host.rx_empty(3):
            raise RuntimeError("lost reserved field")
        fields.append(host.get(3))
    channel, moisture, code = fields
    results.append(dict(model="Opus-XT300", channel=channel, moisture=moisture,
                        temperature_C=code - 40, mic="CHECKSUM"))


def receive(sim, cycles):
    """Run the entire recording plus DRAIN clocks including all readout."""
    results = []
    blocks, rest = divmod(cycles, SERVICE)
    for _ in range(blocks):
        sim.run(SERVICE - 7)
        _service(sim, results)
    sim.run(rest)
    # One triple may be ready already and another in flight at EOF.
    _service(sim, results)
    sim.run(DRAIN - 14)
    _service(sim, results)
    return results
