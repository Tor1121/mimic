"""Ambientweather-F007TH. Only scalar fields cross the host data interface."""
from pathlib import Path

from mimic import regs
from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.sim import Sim

TX_HZ = 8_000
RX_HZ = 80_000
DRAIN = 1024
_SERVICE = 2048
_TX = ("compose", "sign_frame", "repeat_frame", "modulate")
_RX = ("midpoints", "candidates", "verify_frame", "fields")


def _programs(sending, wrong):
    source = Path(__file__).with_name("ambient_weather.pio").read_text()
    if wrong:
        if sending:
            source = source.replace("battery:\n    in null, 1", "battery:\n    in x, 1")
        else:
            source = source.replace("restore_fields:\n    mov osr, isr",
                                    "restore_fields:\n    mov osr, !isr")
    return assemble(source)


def _install(host, names, wrong):
    sending = names == _TX
    programs = _programs(sending, wrong)
    if host.store_banks() != 0:
        raise RuntimeError("unexpected STORE_BANK")
    host.crc_config(0, 8, 0x31, init=0x57)
    if not sending:
        host.bus.write(regs.PAD_IN_INV, 1)
    for sm, name in enumerate(names):
        program = programs[name]
        host.load_program(program, sm)
        config = SMConfig.for_program(program)
        config.set_clkdiv_int_frac(1)
        config.set_in_shift(False, False, 32)
        config.set_out_shift(False, False, 32)
        if sm:
            config.set_tx_link()
        if name in ("sign_frame", "verify_frame"):
            config.set_crc().set_set_pins(24, 3).set_jmp_pin(24)
        elif name == "modulate":
            config.set_set_pins(0, 1).set_out_pins(0, 1)
            config.set_out_shift(False, True, 28)
        elif name == "midpoints":
            config.set_in_pins(0).set_jmp_pin(0).set_tx_peek()
            config.set_watchdog_ticks(program.public["restart"], 132)
        elif name == "candidates":
            config.set_jmp_pin(20)  # IRQ 4
        host.sm_init(sm, config)


def send(value, wrong=False):
    """Send three contiguous copies of a 72.5 F, 54% reading on channel 3."""
    sim = Sim(store=True)
    _install(sim.host, _TX, wrong)
    for field in (value, 3, 725 + 400, 54):
        sim.host.put(0, field)
    sim.host.set_enabled(15)
    # From enable to first symbol, 168 eight-clock symbols, then 50 ms.
    sim.run(294 + 168 * 8 + TX_HZ // 20)
    return sim


def arm(sim, wrong=False):
    _install(sim.host, _RX, wrong)
    sim.host.put(0, 55)  # constant reload for the window counter
    sim.host.set_enabled(15)


def _read_slot(sim, words):
    # Two direct-bus clocks whether a scalar is ready or not.
    if sim.host.rx_empty(3):
        sim.run(1)
    else:
        words.append(sim.host.get(3))


def receive(sim, cycles):
    """Run exactly cycles + DRAIN clocks, counting each direct bus access."""
    words = []
    blocks, tail = divmod(cycles, _SERVICE)
    for _ in range(blocks):
        sim.run(_SERVICE - 10)
        for _ in range(5):
            _read_slot(sim, words)
    sim.run(tail + DRAIN - 20)
    for _ in range(10):
        _read_slot(sim, words)
    readings = []
    for i in range(0, len(words), 5):
        low, channel, raw, humidity, ident = words[i:i + 5]
        readings.append(dict(model="Ambientweather-F007TH", id=ident,
                             channel=channel + 1, battery_ok=1 - low,
                             temperature_F=(raw - 400) / 10,
                             humidity=humidity, mic="CRC"))
    return readings
