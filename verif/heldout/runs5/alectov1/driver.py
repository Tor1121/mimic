"""Alecto V1, for the direct bus of a fresh store-equipped Sim."""
from pathlib import Path

from mimic import regs as R
from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.sim import Sim

TX_HZ = 8000
RX_HZ = 32000
DRAIN = 4096


def _programs(fault=None):
    source = Path(__file__).with_name("alectov1.pio").read_text(encoding="utf-8")
    if fault:
        old, new = fault
        if source.count(old) != 1:
            raise ValueError("ambiguous instruction")
        source = source.replace(old, new)
    return assemble(source)


def _setup(host):
    host.pio_compat(outputs=False)
    if host.store_banks() != 0:
        raise RuntimeError("expected lower bank")


def send(value, wrong=False):
    """Send one temperature burst, with the given logical id."""
    programs = _programs(("set x, 15              ; TX fault site", "set x, 14")
                         if wrong else None)
    sim = Sim()
    host = sim.host
    _setup(host)
    for sm, name in enumerate(("pack", "replay", "pulse")):
        prog = programs[name]
        cfg = SMConfig.for_program(prog).set_clkdiv_int_frac(1)
        cfg.set_in_shift(True, False, 32).set_out_shift(True, False, 32)
        if sm:
            cfg.set_tx_link()
        if sm == 2:
            cfg.set_set_pins(0, 1)
        host.load_program(prog, sm)
        host.sm_init(sm, cfg)
    for field in (value, 213, 7, 4):
        host.put(0, field)
    host.set_enabled(7)
    while not host.bus.read(R.IRQ) & 1:
        pass
    return sim


_PAGES = (
    "collect", "verify", "trailer",
    "startburst", "secondthird", "fourthfifth", "subsequent", "discard",
    "choose", "pairrows", "dispatch", "decimal", "temperature",
    "rainfall", "wind", "common", "remainder",
)


def arm(sim, wrong=False):
    """Install the receiver during idle. The caller owns pad stimulus."""
    programs = _programs(("nop                    ; RX fault site", "jmp x-- reduce")
                         if wrong else None)
    host = sim.host
    _setup(host)
    for page, name in enumerate(_PAGES):
        host.store_page(page, programs[name])
    for sm, name in enumerate(("gaps", "collect", "startburst", "choose")):
        prog = programs[name]
        cfg = SMConfig.for_program(prog).set_clkdiv_int_frac(1)
        cfg.set_in_shift(sm != 3, False, 32).set_out_shift(True, False, 32)
        if sm:
            cfg.set_tx_link().set_wrap(0, 31).set_set_pins(27, 5)
            cfg.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
        if sm == 1:
            cfg.set_jmp_pin(20)  # IRQ4, selects the rain sum
        host.load_program(prog, sm)
        host.sm_init(sm, cfg)
    # JMP PIN samples through low clocks 96, 224 and 320.
    host.put(0, 62)
    host.put(0, 47)
    host.set_enabled(15)


def _reading(a, b, c, model, ident, channel, battery_ok, button):
    """One complete chip report, one FIFO word per scalar."""
    result = dict(id=ident, channel=channel, battery_ok=battery_ok,
                  button=button, mic="CHECKSUM")
    if model == 1:
        tenths = int.from_bytes(b.to_bytes(4, "little"), "little", signed=True)
        result.update(model="AlectoV1-Temperature", humidity=a, temperature_C=tenths / 10)
    elif model == 2:
        result.update(model="AlectoV1-Rain", rain_mm=a / 4)
    elif model == 3:
        result.update(model="AlectoV1-Wind", wind_avg_m_s=a / 5,
                      wind_dir_deg=b, wind_max_m_s=c / 5)
    else:
        raise ValueError("unknown report type")
    return result


def receive(sim, cycles):
    """Run exactly cycles + DRAIN direct-bus clocks, including FIFO service."""
    host = sim.host
    words = []
    # Reserve 16 clocks per 512 for up to eight status+data reads.
    remaining = cycles + DRAIN
    while remaining:
        span = min(512, remaining)
        sim.run(span - min(span, 16))
        budget = min(span, 16)
        while budget >= 2:
            budget -= 1
            if host.rx_empty(3):
                break
            words.append(host.get(3))
            budget -= 1
        sim.run(budget)
        remaining -= span
    return [_reading(*words[i:i + 8]) for i in range(0, len(words) - 7, 8)]
