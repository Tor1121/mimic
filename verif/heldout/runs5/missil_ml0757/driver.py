"""Missil-ML0757, for the frozen Mimic Sim with its direct store bus."""
from pathlib import Path

from mimic import regs
from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.sim import Sim

TX_HZ = 40_000
RX_HZ = 80_000
DRAIN = 4096
POLL = 2048

_SOURCE = Path(__file__).with_name("missil_ml0757.pio").read_text(encoding="utf-8")
_PAGES = ("validate", "submit", "fields", "ballot", "scan", "matched", "insert_row")


def _programs(wrong, original, replacement):
    return assemble(_SOURCE.replace(original, replacement, 1) if wrong else _SOURCE)


def _banks(host, pages=0):
    if host.store_banks(host=pages, pages=pages) != (9 if pages else 0):
        raise RuntimeError("unexpected STORE_BANK readback")


def _config(program):
    return (SMConfig.for_program(program).set_clkdiv_int_frac(1, 0)
            .set_in_shift(False, False, 32).set_out_shift(True, False, 32))


def send(value, wrong=False):
    """Send nine temperature rows, including the final 50 ms space."""
    if not 1 <= value <= 63:
        raise ValueError("ID outside the send range")
    programs = _programs(wrong, "in osr, 12", "in null, 12")
    sim = Sim(store=True)
    host = sim.host
    _banks(host)
    rows, ppm = programs["make_rows"], programs["modulate"]
    host.load_program(rows, 0)
    host.sm_init(0, _config(rows))
    host.load_program(ppm, 1)
    cfg = _config(ppm).set_tx_link().set_set_pins(0, 1).set_jmp_pin(16)
    host.sm_init(1, cfg.set_out_shift(False, False, 32))
    host.put(0, value)
    host.put(0, 216)
    host.enable_in_sync(3)
    # Passive completion polling. Nothing the host does changes the output.
    while not host.bus.read(regs.IRQ) & 2:
        pass
    return sim


def arm(sim, wrong=False):
    """Start in low idle. No physical outputs are mapped on the receiver."""
    programs = _programs(wrong, "mov osr, !y", "mov osr, y")
    host = sim.host
    _banks(host, pages=1)
    for index, name in enumerate(_PAGES):
        host.store_page(index, programs[name])
    for sm, name in enumerate(("gaps", "collect", "validate", "ballot")):
        prog = programs[name]
        host.load_program(prog, sm)
        cfg = _config(prog)
        pc = 0
        if sm == 0:
            cfg.set_jmp_pin(0)
        if sm in (1, 2):
            cfg.set_tx_link()
        if sm == 1:
            pc = prog.public["broken"]
        if sm in (2, 3):
            cfg.set_wrap(0, 31).set_set_pins(27, 5)
            cfg.extctrl |= 1 << regs.EXTCTRL_PAGES_LSB
        if sm == 2:
            cfg.set_jmp_pin(21)  # IRQ5, fifth match
        if sm == 3:
            cfg.set_in_pins(16).set_jmp_pin(19)  # IRQ0 data and IRQ3 reset
            pc = prog.public["restart_vote"]
        host.sm_init(sm, cfg, initial_pc=pc)
    host.look_up(3, writes=True)
    host.enable_in_sync(15)
    sim.run(96)  # initialize all vote counts before the first possible pulse


def _reading(battery_ok, weather, identifier, wind, first):
    result = dict(model="Missil-ML0757", id=identifier, battery_ok=battery_ok)
    if weather:
        steps = {0: 0, 128: 1, 192: 2}.get(wind, wind + 2)
        result.update(rain_mm=first * 45 / 100, wind_avg_km_h=steps * 14 / 10)
    else:
        tenths = int.from_bytes(first.to_bytes(4, "little"), "little", signed=True)
        result.update(temperature_C=tenths / 10)
    return result


def _service(sim, words):
    # Five two-clock slots. Direct FSTAT and RXF reads cost one clock each.
    for _ in range(5):
        if sim.host.rx_empty(2):
            sim.run(1)
        else:
            words.append(sim.host.get(2))


def receive(sim, cycles):
    """Run exactly cycles + DRAIN direct-bus clocks, polling only decoded data."""
    words = []
    blocks, rest = divmod(cycles, POLL)
    for _ in range(blocks):
        sim.run(POLL - 10)
        _service(sim, words)
    sim.run(rest)
    for _ in range(DRAIN // POLL):
        sim.run(POLL - 10)
        _service(sim, words)
    return [_reading(*words[i:i + 5]) for i in range(0, len(words), 5)]
