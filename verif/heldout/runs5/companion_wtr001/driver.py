"""Companion-WTR001 on frozen Mimic. Use the direct bus of a fresh Sim."""
from pathlib import Path

from mimic import regs
from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.sim import Sim

TX_HZ = 250_000
RX_HZ = 50_000
CAPACITY = 1023
DRAIN = 4096 + 3 + 2 * CAPACITY


def _programs(fault=None):
    source = Path(__file__).with_name("companion_wtr001.pio").read_text()
    if fault:
        original, replacement = fault
        source = source.replace(original, replacement, 1)
    return assemble(source)


def _load(host, sm, prog, config):
    host.load_program(prog, sm)
    host.sm_init(sm, config)


def _banks(host, capture=False):
    # Keep pages in bank 0. Give the output stream all of bank 1.
    accepted = host.store_banks(host=int(capture), rx=int(capture))
    if accepted != (5 if capture else 0):
        raise RuntimeError("unexpected STORE_BANK readback")


def send(value, wrong=False):
    """Supply the decimal digit and signed whole degrees as logical inputs."""
    tenths = round(10 * value)
    whole, digit = divmod(tenths, 10)
    if tenths / 10 != value or not -30 <= whole <= 70:
        raise ValueError("expected a temperature in decimal tenths")
    sim = Sim()
    host = sim.host
    _banks(host)
    prog = _programs(("mov x, pins side 0", "mov x, !pins side 0") if wrong else None)
    host.crc_config(0, 1, 1, init_ones=True)
    cfg = SMConfig.for_program(prog["pack_row"])
    cfg.set_crc().set_sideset_pins(24).set_in_pins(25)
    cfg.set_in_shift(True, False, 32).set_out_shift(True, False, 32)
    _load(host, 0, prog["pack_row"], cfg)

    cfg = SMConfig.for_program(prog["pwm"])
    cfg.set_tx_link().set_out_shift(True, False, 14).set_clkdiv_int_frac(61)
    cfg.set_set_pins(0, 1).set_sideset_pins(0)
    _load(host, 1, prog["pwm"], cfg)
    host.put(0, digit)
    host.put(0, whole & 0xffffffff)
    host.enable_in_sync(3)
    # Startup, 75 complete symbols, last sync mark, 50 ms parked low.
    sim.run((6 + 75 * 12 + 6) * 61 + TX_HZ // 20)
    return sim


def arm(sim, wrong=False):
    """Arm while the pad is low. No direction or pad output writes."""
    host = sim.host
    _banks(host)
    prog = _programs(("set y, 10", "set y, 9") if wrong else None)
    host.crc_config(0, 1, 1, residue=1)
    pwm = prog["classify"]
    cfg = SMConfig.for_program(pwm)
    cfg.set_in_shift(False, False, 32).set_in_pins(0).set_jmp_pin(0)
    cfg.set_watchdog_ticks(pwm.public["timeout"], 192)
    _load(host, 0, pwm, cfg)

    for sm in (1, 2, 3):
        entry = prog["decide" if sm == 3 else "candidate"]
        cfg = SMConfig.for_program(entry)
        cfg.set_tx_link().set_in_shift(False, False, 32).set_out_shift(True, False, 32)
        cfg.set_jmp_pin(16 + sm)
        if sm == 3:
            # Program swaps preserve configuration including wrap and side-set.
            cfg.set_set_pins(27, 5).set_sideset(2, optional=True).set_sideset_pins(24)
            cfg.set_in_pins(24).set_crc().set_wrap(0, 31)
            cfg.extctrl |= 1 << regs.EXTCTRL_PAGES_LSB
            for page, name in enumerate(("decide", "validate", "ranges", "scale", "drain")):
                host.store_page(page, prog[name])
        _load(host, sm, entry, cfg)

    _banks(host, capture=True)
    host.stream_rx(3, 0, CAPACITY)
    host.enable_in_sync(15)
    sim.run(8)


def receive(sim, cycles):
    """Return complete readings. One unsigned offset-tenths word per burst."""
    sim.run(cycles)
    sim.run(4096)
    host = sim.host
    left, _ = host.stream_left(rx=True)
    count = CAPACITY - left
    words = host.store_read(0, count)
    sim.run(2 * (CAPACITY - count))
    return [dict(model="Companion-WTR001", temperature_C=(word - 300) / 10,
                 mic="PARITY") for word in words]
