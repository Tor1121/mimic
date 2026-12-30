"""WL-TH6R on the frozen Mimic store bench. Direct register bus."""
from pathlib import Path

from mimic import regs
from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.sim import Sim

TX_HZ = RX_HZ = 200_000
_SOURCE = Path(__file__).with_name("shenzhen_wale_wl_th6r.pio").read_text()


def _programs(fault=None):
    source = _SOURCE
    if fault:
        before, after = fault
        assert source.count(before) == 1
        source = source.replace(before, after)
    return assemble(source)


def _setup(host):
    host.pio_compat(outputs=False)
    host.bus.write(regs.INPUT_SYNC_BYPASS, 0)
    host.crc_config(0, 8, 1, init=0xA5)


def _install(host, sm, program, cfg, entry=0):
    host.load_program(program, sm)
    host.sm_init(sm, cfg.set_clkdiv_int_frac(1), entry)


def send(value, wrong=False):
    """Send a single reading for an ID in 1..63, including five copies."""
    if not 1 <= value <= 63:
        raise ValueError("ID outside the registered range")
    fault = ("in osr, 8               ; TX_FAULT", "in null, 8")
    p = _programs(fault if wrong else None)
    sim = Sim(store=True)
    h = sim.host
    _setup(h)
    if h.store_banks() != 0:
        raise RuntimeError("unexpected TX store selection")
    names = ("source_fields", "add_check", "frame_bytes", "pwm_send")
    for sm, name in enumerate(names):
        prog = p[name]
        c = SMConfig.for_program(prog).set_in_shift(False, False, 32)
        c.set_out_shift(sm != 3, False, 32).set_tx_link(sm != 0)
        if sm == 0:
            c.set_tx_peek()
        if sm == 1:
            c.set_set_pins(24, 2).set_crc()
        if sm == 3:
            c.set_set_pins(0, 1)
        _install(h, sm, prog, c, prog.public.get("fetch", 0))
    h.put(0, value)
    h.sm_set_pindirs(3, 1, 1)
    h.enable_in_sync(15)
    sim.run(84922 + 12)
    return sim


_PAGES = ("acquire", "compare_rows", "new_burst", "older", "unmask",
          "remember", "check_data", "check_sum", "identity", "temperature",
          "below_freezing", "upper_bound", "percentages", "battery_flag",
          "metadata")
_MAILBOX = 768
_READY = 1 << 5
_POLL = 8192
DRAIN = 24576


def arm(sim, wrong=False):
    """Configure a fresh receiver during low idle. Pad 0 stays released."""
    fault = ("mov y, ~null side 1     ; RX_FAULT", "mov y, ~null side 5")
    p = _programs(fault if wrong else None)
    h = sim.host
    _setup(h)
    h.crc_config(1, 8, 1)
    if h.store_banks(host=1, pages=1) != 9:
        raise RuntimeError("cannot load pages")
    for page, name in enumerate(_PAGES):
        h.store_page(page, p[name])
    if h.store_banks(pages=1) != 8:
        raise RuntimeError("cannot select mailbox")
    h.store_write(0, [0])
    for sm, name in enumerate(("pwm_read", "make_octets", "relay", "acquire")):
        prog = p[name]
        c = SMConfig.for_program(prog)
        c.set_in_shift(False, sm == 0, 2 if sm == 0 else 32)
        c.set_out_shift(sm != 2, False, 32)
        if sm == 0:
            c.set_jmp_pin(0).set_watchdog_ticks(prog.public["long_idle"], 641)
        elif sm in (1, 2):
            c.set_tx_link()
        else:
            c.set_in_pins(17).set_jmp_pin(24).set_crc()
            c.set_set_pins(27, 5).set_sideset_pins(24)
            c.set_mov_status(False, 0).set_status_irq(4)
            c.extctrl |= 1 << regs.EXTCTRL_PAGES_LSB
        _install(h, sm, prog, c)
    h.put(0, 75)
    h.look_up(3, writes=True)
    h.enable_in_sync(15)
    sim.run(4)


def _read_mailbox(h):
    sensor, = h.store_read(_MAILBOX, 1, wide=True)
    raw, humidity, battery, low, cycle, pairing = h.store_read(_MAILBOX + 2, 6)
    tenths = int.from_bytes(raw.to_bytes(2, 'little'), 'little', signed=True)
    fields = dict(model="WL-TH6R", id=sensor, temperature_C=tenths / 10,
                  humidity=humidity, battery_pct=battery, cycle=cycle,
                  mic="CHECKSUM")
    if low:
        fields["battery_ok"] = 0
    if pairing:
        fields["pairing"] = pairing
    h.bus.write(regs.IRQ, _READY)
    return fields


def receive(sim, cycles):
    """Poll at fixed offsets. Every service slot costs exactly 22 bus clocks."""
    readings = []
    h = sim.host
    windows, tail = divmod(cycles + DRAIN, _POLL)
    for _ in range(windows):
        sim.run(_POLL - 22)
        if h.bus.read(regs.IRQ) & _READY:
            readings.append(_read_mailbox(h))
        else:
            sim.run(21)
    sim.run(tail)
    return readings
