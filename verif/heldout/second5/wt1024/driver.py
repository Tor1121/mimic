"""WT0124-Pool, direct register bus, fresh store-equipped Sim per burst set."""
from pathlib import Path

from mimic import regs as R
from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.sim import Sim

TX_HZ = RX_HZ = 100_000
DRAIN = 4096
POWER_UP = 0xA7
TENTHS_C = 235
OFFSET = 0x990


def _programs(wrong):
    source = Path(__file__).with_name("wt1024.pio").read_text(encoding="utf-8")
    if wrong:
        # Omit the final inversion of the one's-complement accumulator.
        source = source.replace("mov x, !x", "mov x, x")
    return assemble(source)


def _setup(sim, names, finish, wrong):
    h = sim.host
    programs = _programs(wrong)
    if h.store_banks() != 0:
        raise RuntimeError("need lower store half")
    h.crc_config(0, 8, 1)
    h.store_page(0, programs["checks"])
    h.store_page(1, programs[finish])
    if finish == "rx_finish":
        for page, name in enumerate(("leader", "pulse_rx", "fields", "publish"), 2):
            h.store_page(page, programs[name])
    for sm, name in enumerate(names):
        if name is None:
            continue
        p = programs[name]
        cfg = SMConfig.for_program(p).set_clkdiv_int_frac(1)
        cfg.set_in_shift(False, name in ("fields", "rows"), 8 if name == "fields" else 32)
        cfg.set_out_shift(name in ("pulse_rx", "rows"), name == "pulse_tx", 32)
        if name in ("rows", "checks", "pulse_tx", "fields"):
            cfg.set_tx_link()
        if name == "checks":
            cfg.set_crc().set_in_pins(25).set_sideset_pins(24)
            cfg.set_set_pins(27, 5)
            cfg.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
        elif name == "pulse_tx":
            cfg.set_set_pins(0, 1)
        elif name in ("leader", "fields"):
            cfg.set_jmp_pin(0).set_set_pins(27, 5).set_wrap(0, 31)
            cfg.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
        h.load_program(p, sm)
        h.sm_init(sm, cfg, initial_pc=p.public.get("seek", 0))


def send(value, wrong=False):
    """Supply three logical fields, wait for the PIO end-of-idle IRQ."""
    sim = Sim()
    _setup(sim, (None, "pack_fields", "checks", "pulse_tx"), "tx_finish", wrong)
    h = sim.host
    for field in (POWER_UP, TENTHS_C + OFFSET, value):
        h.put(1, field)
    h.set_enabled(0b1110)
    sim.run(13000)
    while not h.bus.read(R.IRQ) & 1:
        pass
    return sim


def arm(sim, wrong=False):
    """Start the four-stage receiver during low idle."""
    _setup(sim, ("leader", "rows", "checks", "fields"), "rx_finish", wrong)
    sim.host.set_enabled(0b1111)


def receive(sim, cycles):
    """Service only decoded fields, accounting for every direct bus clock."""
    words = []

    def service():
        # Four slots of two clocks. An empty slot substitutes idle for GET.
        for _ in range(4):
            if sim.host.rx_empty(3):
                sim.run(1)
            else:
                words.append(sim.host.get(3))

    blocks, rest = divmod(cycles, 4096)
    for _ in range(blocks):
        sim.run(4096 - 8)
        service()
    sim.run(rest + DRAIN - 8)
    service()
    values = iter(words)
    return [
        dict(model="WT0124-Pool", id=device, channel=channel,
             temperature_C=(raw - OFFSET) / 10, mic="CHECKSUM")
        for device, raw, channel in zip(values, values, values, strict=True)
    ]
