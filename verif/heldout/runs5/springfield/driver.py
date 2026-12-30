"""Springfield soil sensor on the direct register bus of the frozen Sim."""
from pathlib import Path

from mimic import regs
from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.sim import Sim

TX_HZ = 8_000
RX_HZ = 40_000
DRAIN = 3072
_PIO = Path(__file__).with_name("springfield.pio").read_text(encoding="utf-8")


def _programs(host, fault=None):
    source = _PIO
    if fault:
        old, new = fault
        source = source.replace(old, new, 1)
    programs = assemble(source)
    if host.store_banks() != 0:
        raise RuntimeError("unexpected store bank")
    host.crc_config(0, width=4, poly=1)
    return programs


def _load(host, programs, names, configs):
    for sm, (name, cfg) in enumerate(zip(names, configs)):
        host.load_program(programs[name], sm)
        host.sm_init(sm, cfg)


def _configs(programs, names):
    configs = []
    for sm, name in enumerate(names):
        cfg = SMConfig.for_program(programs[name])
        cfg.set_clkdiv_int_frac(1).set_tx_link(sm != 0)
        cfg.set_in_shift(False, False, 32).set_out_shift(False, False, 32)
        configs.append(cfg)
    return configs


def send(value, wrong=False):
    """Return a fresh Sim after the final space. Transmission is autonomous."""
    sim = Sim(store=True)
    host = sim.host
    fault = ("set x, 1             ; button", "set x, 0             ; button")
    programs = _programs(host, fault if wrong else None)
    names = ("build_row", "pulse_tx")
    build, pulse = _configs(programs, names)
    build.set_set_pins(24, 3).set_crc()
    pulse.set_set_pins(0, 1)
    _load(host, programs, names, (build, pulse))
    for field in (value, 234, 6):
        host.put(0, field)
    host.enable_in_sync(3)
    # Even 108 zeros need over 2000 clocks. IRQ0 marks completion
    # on the chip. Polling does not control an edge or change a pad.
    sim.run(2000)
    while not (host.bus.read(regs.IRQ) & 1):
        pass
    return sim


def arm(sim, wrong=False):
    """Configure the four-stage receiver while the external pad is low."""
    host = sim.host
    fault = ("mov x, !x           ; battery OK", "mov x, x            ; battery OK")
    programs = _programs(host, fault if wrong else None)
    names = ("gaps", "rows", "temperature", "fields")
    gaps, rows, temp, fields = _configs(programs, names)
    gaps.set_jmp_pin(0)
    rows.set_out_shift(True, False, 32).set_set_pins(24, 3).set_crc().set_jmp_pin(24)
    _load(host, programs, names, (gaps, rows, temp, fields))
    host.enable_in_sync(15)


def _reading(identifier, battery_ok, button, channel, tenths, moisture):
    # PIO has sign extended the temperature into a full 32-bit FIFO word.
    if tenths >= 2**31:
        tenths -= 2**32
    return dict(model="Springfield-Soil", id=identifier, battery_ok=battery_ok,
                button=button, transmit="MANUAL" if button else "AUTO",
                channel=channel + 1, temperature_C=tenths / 10,
                moisture=moisture * 10, mic="CHECKSUM")


def receive(sim, cycles):
    """Run the recording and fixed drain, counting all direct bus reads."""
    host = sim.host
    words = []
    # At most six field words in any 128 clocks of a profile burst.
    # All status checks and pops take one clock apiece on StoreBus.
    blocks, extra = divmod(cycles + DRAIN, 128)
    sim.run(extra)
    for _ in range(blocks):
        remaining = 128
        for _ in range(6):
            remaining -= 1
            if host.rx_empty(3):
                break
            words.append(host.get(3))
            remaining -= 1
        sim.run(remaining)
    return [_reading(*words[i:i + 6]) for i in range(0, len(words), 6)]
