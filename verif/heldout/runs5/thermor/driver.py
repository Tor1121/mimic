"""Thermor-DG950 on the frozen store-equipped Mimic."""
from pathlib import Path

from mimic import regs as R
from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.sim import Sim

TX_HZ = 500_000
RX_HZ = 50_000
_SOURCE = Path(__file__).with_name("thermor.pio").read_text(encoding="utf-8")


def _programs(wrong, original, substitute):
    if wrong:
        if _SOURCE.count(original) != 1:
            raise ValueError("mutation site must be unique")
        return assemble(_SOURCE.replace(original, substitute))
    return assemble(_SOURCE)


def _setup(host, bank=0):
    accepted = host.store_banks(pages=bank)
    if accepted != bank << 3:
        raise RuntimeError("store bank unavailable")
    host.pio_compat(outputs=False)
    host.bus.write(R.INPUT_SYNC_BYPASS, 0)


def _machine(host, sm, program, *, link=False, pages=False, right=False,
             threshold=32, initial=0):
    cfg = SMConfig.for_program(program)
    cfg.set_in_shift(right, False, 32).set_out_shift(True, False, threshold)
    cfg.set_clkdiv_int_frac(1, 0).set_jmp_pin(0).set_in_pins(0)
    cfg.set_tx_link(link)
    if pages:
        cfg.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
        cfg.set_set_pins(27, 5).set_wrap(0, 31)
    else:
        cfg.set_set_pins(0, 1)
    host.load_program(program, sm)
    host.sm_init(sm, cfg, initial_pc=initial)


def send(value, wrong=False):
    """Send a weather block. The input stream supplies arithmetic operands."""
    if not 1 <= value <= 63:
        raise ValueError("ID outside the send range")
    programs = _programs(wrong, "mov isr, !osr           ; invert ID",
                         "mov isr, osr            ; faulty ID")
    sim = Sim()
    h = sim.host
    _setup(h)
    for page, name in enumerate(("tx_temperature", "tx_wind", "tx_tail"), 1):
        h.store_page(page, programs[name])
    whole, tenths, rain, direction, count, coefficient = 21, 5, 17, 7, 300, 45
    fields = [value, whole, rain, tenths, direction, count, coefficient, tenths, rain]
    h.store_write(0, fields)
    _machine(h, 0, programs["tx_fields"], pages=True)
    _machine(h, 1, programs["tx_pwm"], link=True, threshold=9)
    _machine(h, 2, programs["tx_finish"])
    h.sm_set_pindirs(1, 1, 1)
    h.stream_tx(0, 0, len(fields))
    h.enable_in_sync(7)
    # Let the autonomous burst progress, then poll only its completion flag.
    sim.run(275000)
    while not h.bus.read(R.IRQ) & 2:
        pass
    return sim


_RX_PAGES = (
    "rx_collect", "rx_pair_a", "rx_pair_b", "rx_temp", "rx_rain",
    "rx_direction", "rx_count", "rx_checksum", "rx_optional", "rx_header",
    "rx_values", "rx_weather", "rx_wind", "rx_commit",
)
_DEGREES = (157, 45, 135, 67, 180, 22, 112, 90, 225, 337, 247, 315, 202, 0, 270, 292)
DRAIN = 10_000


def arm(sim, wrong=False):
    """Configure the listener while low. The output-enable latches stay clear."""
    p = _programs(wrong, "mov osr, osr            ; logical ID",
                  "mov osr, !osr           ; faulty ID")
    h = sim.host
    if h.store_banks(host=1, pages=1) != 9:
        raise RuntimeError("page bank unavailable")
    for page, name in enumerate(_RX_PAGES):
        h.store_page(page, p[name])
    _setup(h, bank=1)
    h.store_write(0, [1023])
    h.store_write(16, _DEGREES)
    _machine(h, 0, p["rx_marks"])
    _machine(h, 1, p["rx_rows"], link=True, right=True,
             initial=p["rx_rows"].public["fresh"])
    _machine(h, 2, p["rx_block"], link=True, initial=p["rx_block"].public["idle"])
    _machine(h, 3, p["rx_collect"], link=True, pages=True)
    h.look_up(3, writes=True)
    h.enable_in_sync(15)


def _speed(count, coefficient):
    # Convert integer sensor units with exact rounding at the half-millistep.
    factor = 1_550_000 - 1746 * count if count < 256 else 1_100_000
    raw = factor * max(0, count - coefficient + 45)
    milli, remainder = divmod(raw, 10000)
    if remainder > 5000 or (remainder == 5000 and milli % 2):
        milli += 1
    return milli / 1000


def _readings(words):
    """Consume committed, typed PIO results in the chip's output order."""
    fields = iter(words)
    readings = []
    for pairing in fields:
        item = dict(model="Thermor-DG950", id=next(fields), pairing=pairing,
                    mic="CHECKSUM")
        if not pairing:
            whole, digit, rain = next(fields), next(fields), next(fields)
            direction, count, coefficient = next(fields), next(fields), next(fields)
            item["temperature_C"] = ((whole - 195) * 10 + digit - 245) / 10
            item["rain_rate_mm_h"] = rain / 10
            if direction != 0xffff:
                item["wind_dir_deg"] = direction
            if coefficient != 0xffff:
                item["wind_avg_km_h"] = _speed(count, coefficient)
        readings.append(item)
    return readings


def receive(sim, cycles):
    """Run the opaque recording plus exactly DRAIN direct-bus clocks."""
    sim.run(cycles)
    sim.run(DRAIN - 2048)
    h = sim.host
    cursor, = h.store_read(0, 1)              # 4 clocks
    count = 1023 - cursor
    words = h.store_read(cursor + 1 if count else 0, count)
    sim.run(2048 - 4 - 2 * (1 + count))
    return _readings(reversed(words))
