"""Frozen Mimic direct-bus driver. The only external signal is pad 0."""
from pathlib import Path

from mimic import regs as R
from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.sim import Sim

TX_HZ = 8_000
RX_HZ = 24_000
SERVICE = 1024
DRAIN = 6 * SERVICE
PAGES = ("clear_rows", "accept_row", "scan_rows", "compare_words",
         "insert_row", "tally", "forward_row", "suppress")


def _programs(host, fault=None):
    if host.store_banks(pages=1) != 8:
        raise RuntimeError("Store bank selection failed")
    host.pio_compat(outputs=False)
    source = Path(__file__).with_name("prologue.pio").read_text(encoding="utf-8")
    if fault:
        before, after = fault
        if source.count(before) != 1:
            raise ValueError("Ambiguous mutation")
        source = source.replace(before, after)
    return assemble(source)


def _load(host, sm, program, cfg, pc=0):
    host.load_program(program, sm)
    host.sm_init(sm, cfg.set_clkdiv_int_frac(1), initial_pc=pc)


def send(value, wrong=False):
    """Send one complete burst for a logical device id."""
    sim = Sim(store=True)
    h = sim.host
    fault = ("set x, 9             ; flags", "set x, 13            ; flags")
    p = _programs(h, fault if wrong else None)
    a, b = p["pack"], p["transmit"]
    _load(h, 0, a, SMConfig.for_program(a).set_in_shift(False, False, 32))
    cfg = SMConfig.for_program(b).set_out_shift(False, False, 32)
    cfg.set_set_pins(0, 1).set_jmp_pin(20).set_tx_link()
    _load(h, 1, b, cfg)
    for field in (value, 215, 53):
        h.put(0, field)
    h.enable_in_sync(3)
    # Only SM1 determines the waveform and terminal idle.
    for _ in range(700):
        sim.run(15)
        if h.bus.read(R.IRQ) & 1:
            return sim
    raise TimeoutError("Missing end-of-transmission interrupt")


def arm(sim, wrong=False):
    """Configure a fresh, idle Sim before its first recording clock."""
    h = sim.host
    fault = ("mov osr, isr         ; payload", "mov osr, !isr        ; payload")
    p = _programs(h, fault if wrong else None)
    if h.store_banks(host=1, pages=1) != 9:
        raise RuntimeError("Page write bank unavailable")
    for i, name in enumerate(PAGES):
        h.store_page(i, p[name])
    if h.store_banks(pages=1) != 8:
        raise RuntimeError("Data bank unavailable")

    cfg = SMConfig.for_program(p["gaps"]).set_jmp_pin(0).set_fifo_join("rx")
    cfg.set_in_shift(False, True, 2).set_mov_status(False, 0).set_status_irq(4)
    _load(h, 0, p["gaps"], cfg)
    cfg = SMConfig.for_program(p["rows"]).set_tx_link().set_jmp_pin(21)
    cfg.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
    _load(h, 1, p["rows"], cfg, p["rows"].public["begin_row"])
    cfg = SMConfig().set_wrap(0, 31).set_tx_link().set_set_pins(27, 5)
    cfg.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
    cfg.set_jmp_pin(19).set_mov_status(False, 0).set_status_irq(6)
    cfg.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    _load(h, 2, p["clear_rows"], cfg)
    cfg = SMConfig.for_program(p["fields"]).set_fifo_join("rx").set_in_pins(17)
    cfg.set_in_shift(True, False, 32).set_out_shift(False, False, 32)
    _load(h, 3, p["fields"], cfg)
    h.look_up(2, writes=True)
    h.enable_in_sync(15)
    sim.run(256)


def _reading(subtype, ident, battery, button, channel_code, tenths, humidity):
    result = dict(model="Prologue-TH", subtype=subtype, id=ident,
                  battery_ok=battery, button=button, channel=channel_code + 1,
                  temperature_C=(tenths if tenths < 2048 else tenths - 4096) / 10)
    if humidity != 0xCC:
        result["humidity"] = humidity
    return result


def receive(sim, cycles):
    """Read already separated fields. Each service window costs exactly 16 clocks."""
    h = sim.host
    words = []

    def window():
        sim.run(SERVICE - 16)
        for _ in range(8):
            if h.rx_empty(3):
                sim.run(1)
            else:
                words.append(h.get(3))

    for _ in range(cycles // SERVICE):
        window()
    sim.run(cycles % SERVICE)
    for _ in range(DRAIN // SERVICE):
        window()
    return [_reading(*words[i:i+7]) for i in range(0, len(words) - 6, 7)]
