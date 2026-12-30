"""Funkbus remote. Direct Sim register bus, one fresh chip per exchange."""
from pathlib import Path

from mimic import regs
from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.sim import Sim

TX_HZ = 20_000
RX_HZ = 80_000
DRAIN_CLOCKS = 1024
POLL_CLOCKS = 32
FIELDS = ("id", "battery_ok", "command", "group", "action", "repeat", "longpress")
SOURCE = Path(__file__).with_name("funkbus_remote.pio").read_text(encoding="utf-8")


def _setup(host, sending, wrong):
    source = SOURCE
    if wrong:
        old, new = (("set x, 5", "set x, 4") if sending
                    else ("mov osr, ~x", "mov osr, x"))
        source = source.replace(old, new, 1)
    programs = assemble(source)
    if host.store_banks() != 0:
        raise RuntimeError("unexpected store bank")
    host.crc_config(0, 4, 1)
    host.crc_config(1, 1 if sending else 5, 1)
    pages = (("suffix", "finish_tx") if sending else
             ("fold", "suffix", "finish_rx", "validate", "publish"))
    for index, name in enumerate(pages, start=int(sending)):
        host.store_page(index, programs[name])
    return programs


def _config(program, *, linked=False, pages=False, right=False):
    cfg = SMConfig.for_program(program)
    cfg.set_clkdiv_int_frac(1, 0)
    cfg.set_in_shift(right, False, 32).set_out_shift(True, False, 32)
    cfg.set_tx_link(linked)
    if pages:
        cfg.set_set_pins(27, 5)
        cfg.extctrl |= 1 << regs.EXTCTRL_PAGES_LSB
        cfg.set_wrap(0, 31)
    return cfg


def _install(host, sm, program, cfg, entry=0):
    host.load_program(program, sm)
    host.sm_init(sm, cfg, entry)


def _fold(host, sm, program):
    cfg = _config(program, linked=True, pages=True)
    cfg.set_crc().set_sideset_pins(24).set_in_pins(25).set_jmp_pin(24)
    _install(host, sm, program, cfg)


def send(value, wrong=False):
    """Supply just the logical ID. All pins see external zero throughout."""
    sim = Sim(store=True)
    host = sim.host
    p = _setup(host, True, wrong)
    _install(host, 0, p["fields_tx"], _config(p["fields_tx"], right=True))
    _fold(host, 1, p["fold"])
    cfg = _config(p["modulate"], linked=True)
    cfg.set_set_pins(0, 1).set_jmp_pin(20).set_out_shift(True, True, 32)
    _install(host, 2, p["modulate"], cfg)
    host.put(0, value)
    host.enable_in_sync(0b0111)
    # Fixed observation window, no bus service. The modulator parks low.
    sim.run(520 + 48 * 20 + 30 + 1000)
    return sim


def arm(sim, wrong=False):
    """Start the four-stage receiver in low idle."""
    host = sim.host
    p = _setup(host, False, wrong)
    front = p["intervals"]
    _install(host, 0, front, _config(front).set_jmp_pin(0), front.public["rising"])
    rows = p["rows"]
    _install(host, 1, rows, _config(rows, linked=True, right=True), rows.public["new_row"])
    _fold(host, 2, p["fold"])
    valid = p["validate"]
    _install(host, 3, valid, _config(valid, linked=True, pages=True))
    host.enable_in_sync(0b1111)


def receive(sim, cycles):
    """Read only complete field values. Each direct bus read costs one clock."""
    host = sim.host
    clocks = cycles + DRAIN_CLOCKS
    records = []
    values = []
    for _ in range(clocks // POLL_CLOCKS):
        sim.run(POLL_CLOCKS - 2)
        if host.rx_empty(3):
            sim.run(1)
        else:
            values.append(host.get(3))
            if len(values) == len(FIELDS):
                records.append(dict(model="Funkbus-Remote", type=4, subtype=3,
                                    **dict(zip(FIELDS, values)), mic="CHECKSUM"))
                values.clear()
    sim.run(clocks % POLL_CLOCKS)
    return records
