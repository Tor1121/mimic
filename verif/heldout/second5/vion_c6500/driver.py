"""Host setup and readout for the Vion wind experiment."""
from pathlib import Path

from mimic import regs
from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.sim import Sim


TX_HZ = RX_HZ = 500_000
SOURCE = Path(__file__).with_name("vion_c6500.pio").read_text(encoding="utf-8")


def _programs(direction, wrong):
    source = SOURCE
    if wrong:
        token = "mov osr, !y              ; " + direction + " mutation"
        if source.count(token) != 1:
            raise ValueError("missing mutation site")
        source = source.replace(token, "mov osr, y")
    return assemble(source)


def _bank(host, upper):
    if host.store_banks(host=upper, pages=1) != 8 + upper:
        raise RuntimeError("store bank selection failed")


def _config(program, pages=False):
    cfg = SMConfig.for_program(program).set_clkdiv_int_frac(1, 0)
    cfg.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
    if pages:
        cfg.set_set_pins(27, 5)
        cfg.extctrl |= 1 << regs.EXTCTRL_PAGES_LSB
        cfg.set_wrap(0, 31)
    return cfg


def send(value, wrong=False):
    sim = Sim(store=True)
    h = sim.host
    programs = _programs("TX", wrong)
    h.pio_compat(outputs=False)
    _bank(h, 1)
    h.store_page(1, programs["second_row"])
    _bank(h, 0)
    # Raw sensor units, exactly one word per logical field.
    h.store_write(0, [value, 25, 52, 37, 315, 123, 359])
    for sm, name in enumerate(("fields", "pack", "repeat_rows", "pwm")):
        p = programs[name]
        cfg = _config(p, pages=(sm == 2))
        if sm:
            cfg.set_tx_link()
        if sm <= 1:
            cfg.set_in_shift(True, sm == 1, 32)
        if sm == 3:
            cfg.set_set_pins(0, 1)
        h.load_program(p, sm)
        h.sm_init(sm, cfg)
    h.sm_set_pindirs(3, 1, 1)
    h.stream_tx(0, 0, 7)
    h.enable_in_sync(15)
    # Fixed observation interval, including 25,000 clocks after last fall.
    sim.run(11 + 36_429 + 25_000)
    return sim


_RX_PAGES = ("capture", "compare_rows", "discard_row", "verify_sum",
             "average", "maximum", "instant", "identifier", "save", "quiet")
_RESULT_TOP = 1023
_CAPACITY = 144 * 7
DRAIN = 4096 + 6 + 2 * _CAPACITY


def arm(sim, wrong=False):
    h = sim.host
    programs = _programs("RX", wrong)
    h.pio_compat(outputs=False)
    _bank(h, 1)
    for address, name in enumerate(_RX_PAGES):
        h.store_page(address, programs[name])
    _bank(h, 0)
    h.store_write(10, [_RESULT_TOP])
    for sm, name in enumerate(("classify", "collect", "capture", "silence")):
        p = programs[name]
        cfg = _config(p, pages=(sm == 2))
        if sm == 0:
            cfg.set_jmp_pin(0).set_watchdog_ticks(p.public["row_gap"], 294)
        elif sm == 1:
            cfg.set_tx_link()
        elif sm == 2:
            cfg.set_in_pins(17).set_jmp_pin(18)
        else:
            cfg.set_watchdog_ticks(p.public["reset_burst"], 4999)
        h.load_program(p, sm)
        h.sm_init(sm, cfg)
    h.look_up(2, writes=True)
    h.enable_in_sync(15)


def _reading(identifier, average, maximum, instant, avg_dir, max_dir, inst_dir):
    return dict(model="Vion-C6500", id=identifier,
                wind_avg_km_h=average / 2, wind_max_km_h=maximum / 2,
                wind_spd_km_h=instant / 2, wind_avg_dir_deg=avg_dir,
                wind_max_dir_deg=max_dir, wind_dir_deg=inst_dir, mic="CHECKSUM")


def receive(sim, cycles):
    sim.run(cycles)
    sim.run(DRAIN - 6 - 2 * _CAPACITY)
    # Two pointer writes and one cursor read cost six direct-bus clocks.
    # Read only committed fields, reserving two clocks per unused slot too.
    cursor, = sim.host.store_read(10, 1)
    count = _RESULT_TOP - cursor
    fields = sim.host.store_read((cursor + 1) % 1024, count)
    sim.run(2 * (_CAPACITY - count))
    fields.reverse()
    return [_reading(*fields[i:i+7]) for i in range(0, count, 7)]
