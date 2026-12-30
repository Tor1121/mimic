"""WT450-TH, for the direct register bus of a fresh store-equipped Sim."""

from pathlib import Path

from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.sim import Sim

TX_HZ = RX_HZ = 62_500
CAPACITY = 1020                   # 170 sets of six extracted values
SETTLE = 1600
DRAIN = SETTLE + 4 + 2 * CAPACITY


def _programs(fault=None):
    source = Path(__file__).with_name("wt450.pio").read_text(encoding="utf8")
    if fault:
        original = {"tx": "set x, 12", "rx": "set y, 12"}[fault]
        source = source.replace(original, original.replace("12", "13"), 1)
    return assemble(source)


def _setup(host, sms):
    if host.store_banks() != 0:
        raise RuntimeError("Expected all users in bank zero")
    host.crc_config(0, 2, 1)
    for sm, (program, config, pc) in enumerate(sms):
        config.set_clkdiv_int_frac(1)
        if sm:
            config.set_tx_link()
        host.load_program(program, sm)
        host.sm_init(sm, config, pc)


def send(value, wrong=False):
    """Send one normal three-event series. Preserve all clocks."""
    sim = Sim(store=True)
    host = sim.host
    p = _programs("tx" if wrong else None)
    a, b, c = (p[name] for name in ("packet", "parity", "modulate"))
    pack = SMConfig.for_program(a).set_in_shift(False, False, 32)
    parity = SMConfig.for_program(b).set_out_shift(False, False, 32)
    parity.set_set_pins(24, 3).set_crc()
    wire = SMConfig.for_program(c).set_in_shift(False, False, 32)
    wire.set_set_pins(0, 1).set_out_pins(0, 1).set_out_shift(True, False, 32)
    _setup(host, [(a, pack, 0), (b, parity, 0), (c, wire, c.public["begin"])])
    host.sm_set_pindirs(2, 1, 1)
    host.put(0, value)
    host.enable_in_sync(7)
    # Pipeline fill, then three times (72 data halves + 3 trailer halves + idle).
    sim.run(33 + 3 * (75 * 61 + 3125))
    return sim


def arm(sim, wrong=False):
    """Arm during idle, ready for a first mark on the next clock."""
    p = _programs("rx" if wrong else None)
    a, b, c, d = (p[name] for name in ("widths", "decode", "bounds", "fields"))
    widths = SMConfig.for_program(a).set_jmp_pin(0).set_in_shift(False, True, 5)
    widths.set_watchdog_ticks(a.public["timeout"], 16)
    decode = SMConfig.for_program(b).set_jmp_pin(24).set_in_shift(False, False, 32)
    decode.set_set_pins(24, 3).set_crc().set_out_shift(True, False, 32)
    bounds = SMConfig.for_program(c).set_out_shift(False, False, 32)
    fields = SMConfig.for_program(d).set_out_shift(False, False, 32)
    _setup(sim.host, [(a, widths, a.public["idle"]), (b, decode, b.public["resetrow"]),
                      (c, bounds, 0), (d, fields, 0)])
    sim.host.stream_rx(3, 0, CAPACITY)
    sim.host.enable_in_sync(15)


def receive(sim, cycles):
    """Direct StoreBus. Allow DRAIN clocks in total after the recording."""
    sim.run(cycles)
    sim.run(SETTLE)
    host = sim.host
    left, _ = host.stream_left(rx=True)
    host.stream_rx(3, 0, 0)
    values = host.store_read(0, CAPACITY - left)
    sim.run(2 * left)
    data = iter(values)
    return [
        dict(model="WT450-TH", id=house, channel=channel + 1, battery_ok=1 - low,
             humidity=rh, temperature_C=round(temp / 16 - 50, 3), seq=seq)
        for house, channel, low, rh, temp, seq in zip(*[data] * 6, strict=True)
    ]
