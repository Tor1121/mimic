"""Esperanza EWS on frozen Mimic. Only setup, completion and field I/O."""
from pathlib import Path

from mimic import regs
from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.sim import Sim

TX_HZ = 4_000
RX_HZ = 40_000
DRAIN = 3072
WORDS = 1020
_SOURCE = Path(__file__).with_name("esperanza_ews.pio").read_text(encoding="utf-8")


def _setup(host, names, fault=None):
    source = _SOURCE
    if fault:
        old, new = fault
        if source.count(old) != 1:
            raise ValueError("mutation target is not unique")
        source = source.replace(old, new)
    programs = assemble(source)
    if host.store_banks() != 0:
        raise RuntimeError("expected all store users in lower half")
    configs = []
    for sm, name in enumerate(names):
        program = programs[name]
        host.load_program(program, sm)
        cfg = SMConfig.for_program(program).set_clkdiv_int_frac(1)
        cfg.set_in_shift(False, False, 32).set_out_shift(False, False, 32)
        configs.append(cfg)
    return configs, programs


def send(value, wrong=False):
    """value is the logical sensor ID. The other sensor fields are fixed."""
    sim = Sim(store=True)
    host = sim.host
    names = ("pack_fields", "frame_bits", "pulse_train")
    fault = ("set pins, 1              ; CRC on", "set pins, 0") if wrong else None
    (pack, frame, train), programs = _setup(host, names, fault)
    host.crc_config(0, 4, 3)
    pack.set_out_shift(True, False, 32)
    frame.set_tx_link().set_crc().set_set_pins(24, 3)
    train.set_out_shift(True, False, 32).set_tx_link().set_sideset_pins(0).set_set_pins(0, 1)
    host.sm_init(0, pack)
    host.sm_init(1, frame)
    host.sm_init(2, train, programs["pulse_train"].public["entry"])
    for field in (value, 3 - 1, 723 + 900, 54):
        host.put(0, field)
    host.enable_in_sync(7)
    # No writes or FIFO service. Only observe the final completion flag.
    # Completion is on a fixed polling phase: each additional one in
    # the repeated row costs 6 * 8 clocks. Poll without inspecting data.
    sim.run(3117)
    for _ in range(43):
        if host.bus.read(regs.IRQ) & 1:
            return sim
        sim.run(47)
    raise TimeoutError("no completion IRQ")


def arm(sim, wrong=False):
    """Start the four-stage receiver on a fresh, low-idle Sim."""
    host = sim.host
    names = ("gaps", "rows", "validate", "extract_fields")
    fault = ("mov osr, !osr", "mov osr, osr") if wrong else None
    configs, _ = _setup(host, names, fault)
    gaps, rows, validate, extract = configs
    host.crc_config(0, 4, 3)
    host.crc_config(1, 4, 3, residue=0xC)
    gaps.set_jmp_pin(0)
    rows.set_in_pins(20).set_jmp_pin(21).set_mov_status(False, 0).set_status_irq(7)
    validate.set_tx_link().set_crc().set_set_pins(24, 3).set_jmp_pin(24)
    extract.set_tx_link().set_in_shift(True, False, 32)
    for sm, cfg in enumerate(configs):
        host.sm_init(sm, cfg)
    host.stream_rx(3, 0, WORDS)
    host.enable_in_sync(15)


def receive(sim, cycles):
    """Run the whole recording. The direct StoreBus drain lasts DRAIN clocks."""
    host = sim.host
    sim.run(cycles)
    sim.run(1024)                       # settle final gap, CRC and field pushes
    left, _ = host.stream_left(rx=True)
    host.stream_rx(3, 0, 0)            # stop at quiescence
    count = WORDS - left
    fields = host.store_read(0, count)
    sim.run(DRAIN - 1024 - 4 - 2 * count)
    readings = []
    for i in range(0, count, 5):
        ok, sensor, channel, temperature, humidity = fields[i:i + 5]
        readings.append(dict(model="Esperanza-EWS", id=sensor, channel=channel + 1,
                             battery_ok=ok, temperature_F=(temperature - 900) / 10,
                             humidity=humidity, mic="CRC"))
    return readings
