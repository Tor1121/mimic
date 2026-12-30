"""TS-FT002 direct-bus bench. All message processing is in ts_ft002.pio."""
from pathlib import Path

from mimic import regs
from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.sim import Sim

TX_HZ = 250_000
RX_HZ = 250_000
DRAIN = 1024
_PERIOD = 4096
_SOURCE = Path(__file__).with_name("ts_ft002.pio").read_text(encoding="utf-8")


def _programs(wrong, old, new):
    return assemble(_SOURCE.replace(old, new, 1) if wrong else _SOURCE)


def _setup(host, sync):
    if host.store_banks() != 0:
        raise RuntimeError("Unexpected store bank selection")
    host.pio_compat(outputs=False)
    # In the receiver sync was already validated by SM1. Its contribution
    # in the left-shifting register is bit-reversed FA = 5F.
    host.crc_config(0, 8, 1, init=sync)


def _config(program, link=False):
    cfg = SMConfig.for_program(program).set_clkdiv_int_frac(1)
    cfg.set_out_shift(True, False, 32).set_in_shift(False, False, 32)
    return cfg.set_tx_link(link)


def _load(host, sm, program, cfg, entry=None):
    host.load_program(program, sm)
    host.sm_init(sm, cfg, program.public[entry] if entry else 0)


def send(value, wrong=False):
    """One burst. Only logical temperature, depth and ID cross the bus."""
    sim = Sim(store=True)
    host = sim.host
    p = _programs(wrong, "set pins, 3", "set pins, 1")
    _setup(host, 0)
    a, b, c = p["pack_fields"], p["serialize"], p["ppm"]
    _load(host, 0, a, _config(a))
    _load(host, 1, b, _config(b, True).set_crc().set_set_pins(24, 3))
    _load(host, 2, c, _config(c, True).set_set_pins(0, 1))
    for field in (223 + 400, 347, value):
        host.put(0, field)
    host.enable_in_sync(0b111)
    # One direct-bus clock per read. IRQ0 announces the end of the
    # PIO-counted quiet time. No host write after enabling.
    sim.run(47_000)
    for _ in range(24_000):
        if host.bus.read(regs.IRQ) & 1:
            return sim
    raise TimeoutError("No burst completion IRQ")


def arm(sim, wrong=False):
    """Configure a fresh store-equipped Sim during low idle."""
    host = sim.host
    p = _programs(wrong, "set y, 17", "set y, 16")
    _setup(host, 0x5F)
    a, b, c, d = p["gaps"], p["sync_suffix"], p["check_row"], p["fields"]
    _load(host, 0, a, _config(a).set_jmp_pin(0))
    _load(host, 1, b, _config(b, True), "seek")
    check = _config(c, True).set_crc().set_set_pins(24, 3).set_jmp_pin(24)
    _load(host, 2, c, check.set_in_shift(True, False, 32), "begin_row")
    _load(host, 3, d, _config(d, True).set_in_shift(False, True, 8), "header")
    host.enable_in_sync(0b1111)


def _drain_fifo(sim, words):
    # Each slot costs two direct-bus clocks, even with no new data.
    for _ in range(8):
        if sim.host.rx_empty(3):
            sim.run(1)
        else:
            words.append(sim.host.get(3))


def receive(sim, cycles):
    """Run the entire recording and exactly DRAIN additional clocks."""
    words = []
    blocks, tail = divmod(cycles, _PERIOD)
    for _ in range(blocks):
        sim.run(_PERIOD - 16)
        _drain_fifo(sim, words)
    sim.run(tail)
    sim.run(DRAIN - 16)
    _drain_fifo(sim, words)
    readings = []
    for i in range(0, len(words), 5):
        ident, depth, flags, temperature, seconds = words[i:i+5]
        readings.append(dict(model="TS-FT002", id=ident, depth_cm=depth,
                             temperature_C=(temperature - 400) / 10,
                             flags=flags, interval_s=seconds, mic="CHECKSUM"))
    return readings
