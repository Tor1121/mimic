"""Hyundai-WS on Mimic. Both entry points use the direct Sim register bus."""

from pathlib import Path

from mimic import regs as R
from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.sim import Sim

TX_HZ = 125_000
RX_HZ = 125_000
SERVICE = 128
DRAIN = 4096
_SOURCE = Path(__file__).with_name("wssensor.pio").read_text(encoding="utf-8")


def _programs(wrong, old, new):
    source = _SOURCE.replace(old, new, 1) if wrong else _SOURCE
    return assemble(source)


def _setup(host, page_bank):
    host.pio_compat(outputs=False)
    mask = host.store_banks(host=page_bank, pages=page_bank)
    if mask != 9 * page_bank:
        raise RuntimeError("store bank selection failed")


def _config(prog):
    cfg = SMConfig.for_program(prog).set_clkdiv_int_frac(1)
    cfg.set_in_shift(False, False, 32)
    return cfg.set_out_shift(True, False, 32)


def send(value, wrong=False):
    """Load one set of independent fields. The SM generates the entire burst."""
    prog = _programs(wrong, "in osr, 1            ; battery",
                     "in null, 1           ; battery")["weather_tx"]
    sim = Sim(store=True)
    host = sim.host
    _setup(host, 0)
    host.load_program(prog, 0)
    cfg = _config(prog).set_set_pins(0, 1).set_fifo_join("tx")
    cfg.set_out_shift(False, False, 24)
    host.sm_init(0, cfg)
    host.sm_set_pindirs(0, 1, 1)
    for field in (-57, 1, 0, 3, value):
        host.put(0, field & 0xFFFFFFFF)
    host.set_enabled(1)

    # Read-only completion poll. Each additional one adds exactly one
    # polling period over 23 copies. The last falling edge is 1767 clocks
    # into its period, so 993 clocks of the permanent low are recorded
    # already. No host operation changes a level during transmission.
    while True:
        sim.run(2759)
        if sim.bus.read(R.IRQ) & 1:
            break
    sim.run(6250 - 993)
    return sim


def arm(sim, wrong=False):
    """Configure four machines while low, leaving all physical pads released."""
    p = _programs(wrong, "jmp x-- logical_channel", "jmp logical_channel")
    h = sim.host
    _setup(h, 1)
    h.store_page(0, p["append_row"])
    h.store_page(1, p["scan_rows"])
    for sm, name in enumerate(("gaps", "rows", "readings", "append_row")):
        h.load_program(p[name], sm)

    h.sm_init(0, _config(p["gaps"]).set_jmp_pin(0))
    # Compare on low ticks 3,5,...187, then 190,192,...300,
    # then 306,308,...550. Each dispatch follows a rising edge or timeout.
    h.put(0, 92 | (55 << 8) | (122 << 16))
    rows = p["rows"]
    cfg = _config(rows).set_tx_link().set_mov_status(False, 5)
    h.sm_init(1, cfg, initial_pc=rows.public["new_burst"])
    h.sm_init(2, _config(p["readings"]).set_tx_link().set_jmp_pin(21))
    cfg = _config(p["append_row"]).set_set_pins(27, 5)
    cfg.set_in_pins(16).set_jmp_pin(18)
    cfg.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    h.sm_init(3, cfg)
    h.look_up(3, writes=True)
    h.enable_in_sync(0b1111)
    sim.run(16)


def receive(sim, cycles):
    """Service the decoded field FIFO every 128 clocks, including in drain."""
    fields = []
    h = sim.host
    for _ in range((cycles + DRAIN) // SERVICE):
        sim.run(SERVICE - 2)
        if h.rx_empty(2):
            sim.run(1)
        else:
            fields.append(h.get(2))
    sim.run((cycles + DRAIN) % SERVICE)

    result = []
    for i in range(0, len(fields), 5):
        sensor, channel, button, battery, tenths = fields[i:i + 5]
        if tenths >= 1 << 31:
            tenths -= 1 << 32
        result.append(dict(model="Hyundai-WS", id=sensor, channel=channel,
                           battery_ok=battery, temperature_C=tenths / 10,
                           button=button))
    return result
