"""Fine Offset WH2 for the store-equipped Mimic direct-bus Sim."""
from pathlib import Path

from mimic import regs as R
from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.sim import Sim

TX_HZ = 8_000
RX_HZ = 200_000
STORE_BANK = 0x8           # pages high, host and streams low during operation
CAPACITY = 1020            # 204 complete five-word reports
SETTLE = 7000
DRAIN = SETTLE + 1 + 1 + 2 + 2 * CAPACITY
PAGES = ("prefix", "body", "check_crc", "trailer", "classify", "wh_five", "extra_byte")
MODELS = ("Fineoffset-TelldusProove", "Fineoffset-WH2", "Fineoffset-WH5",
          "Fineoffset-WH2A", "TFA-303225")
SOURCE = Path(__file__).with_name("fineoffset_WH2.pio").read_text(encoding="utf-8")


def _programs(change=None):
    source = SOURCE
    if change:
        before, after = change
        if source.count(before) != 1:
            raise ValueError("ambiguous instruction change")
        source = source.replace(before, after)
    return assemble(source)


def _setup(host, writing_pages=False):
    host.pio_compat(outputs=False)
    host.bus.write(R.INPUT_SYNC_BYPASS, 0)
    host.crc_config(0, 8, 0x31)
    _banks(host, writing_pages)


def _banks(host, writing_pages):
    accepted = host.store_banks(host=int(writing_pages), pages=1)
    if accepted != (STORE_BANK | int(writing_pages)):
        raise RuntimeError("unexpected STORE_BANK mask")


def send(value, wrong=False):
    """Supply only the three logical fields. SM0 owns all edges and the tail."""
    sim = Sim(store=True)
    host = sim.host
    _setup(host)
    fault = ("set pins, 1 side 0", "set pins, 0 side 0")
    prog = _programs(fault if wrong else None)["wh_send"]
    cfg = SMConfig.for_program(prog).set_clkdiv(1)
    cfg.set_set_pins(24, 3).set_sideset_pins(0).set_crc()
    cfg.set_in_shift(False, False, 32).set_out_shift(False, False, 32)
    host.load_program(prog, 0)
    host.sm_init(0, cfg)
    host.sm_set_pindirs(0, 1, 1)
    for field in (value, 234, 56):
        host.put(0, field)
    host.set_enabled(1)
    # Even 48 long marks and 47 ordinary gaps finish before this point.
    # Only poll for completion in the final low. Never write while active.
    sim.run(970)
    for _ in range(400):
        if host.bus.read(R.IRQ) & 1:
            return sim
    raise TimeoutError("TX completion IRQ missing")


def arm(sim, wrong=False):
    """Load the seven pages and leave all four machines listening at idle."""
    host = sim.host
    _setup(host, writing_pages=True)
    fault = ("set y, 4                ; type", "set y, 5                ; type")
    programs = _programs(fault if wrong else None)
    for page, name in enumerate(PAGES):
        host.store_page(page, programs[name])
    _banks(host, False)

    for sm, name in enumerate(("widths", "prefix", "classify", "fields")):
        prog = programs[name]
        cfg = SMConfig.for_program(prog).set_clkdiv(1)
        cfg.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
        if sm:
            cfg.set_tx_link()
        if sm == 0:
            cfg.set_jmp_pin(0).set_watchdog_ticks(prog.public["separator"], 235)
        if sm in (1, 2):
            cfg.set_wrap(0, 31).set_set_pins(27, 5)
            cfg.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
        if sm == 1:
            cfg.set_sideset_pins(24).set_crc().set_jmp_pin(24)
        host.load_program(prog, sm)
        host.sm_init(sm, cfg)
    host.stream_rx(3, 0, CAPACITY)
    host.enable_in_sync(15)
    sim.run(8)


def _reading(model, humidity, raw, flag, identity):
    """Convert the already separated SM3 fields to their published units."""
    if model in (2, 4):
        tenths = raw - 400
    else:
        tenths = -raw if flag else raw
    result = {"model": MODELS[model], "id": identity, "temperature_C": tenths / 10,
              "mic": "CRC"}
    if humidity != 255:
        result["humidity"] = humidity
    if model == 4:
        result["battery_ok"] = 1 - flag
    return result


def receive(sim, cycles):
    """No host service during input. Drain in exactly DRAIN additional clocks."""
    sim.run(cycles)
    sim.run(SETTLE)
    host = sim.host
    remaining, _ = host.stream_left(rx=True)
    # Only SM3 pushes to this stream and it has finished the final report.
    host.bus.write(R.STREAM_RX, 0)
    words = host.store_read(0, CAPACITY - remaining)
    sim.run(2 * remaining)
    return [_reading(*words[i:i + 5]) for i in range(0, len(words), 5)]
