"""Cotech-367959 bench for the frozen Mimic simulator. See REPORT.md."""
from pathlib import Path

from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.sim import Sim

TX_HZ = 32_000
RX_HZ = 40_000
RECORD_WORDS = 11
CAPACITY = 93
DRAIN = 200 + 2 + CAPACITY * 28

_SOURCE = Path(__file__).with_name("cotech_36_7959.pio").read_text(encoding="utf-8")


def _load(host, fault):
    source = _SOURCE
    if fault:
        old, new = fault
        if source.count(old) != 1:
            raise ValueError("mutation site must be unique")
        source = source.replace(old, new)
    if host.store_banks() != 0:
        raise RuntimeError("expected bank zero on a fresh chip")
    host.crc_config(0, 8, 0x31, init=0xC0)
    return assemble(source)


def _install(host, index, program, config, entry=0):
    host.load_program(program, index)
    host.sm_init(index, config, initial_pc=entry)


def send(value, wrong=False):
    """Generate one complete TX trace with zero external inputs."""
    sim = Sim()
    host = sim.host
    programs = _load(host, wrong and ("checkbit:\n    out x, 1",
                                      "checkbit:\n    set x, 1"))
    pack = programs["pack"]
    cfg = SMConfig.for_program(pack).set_clkdiv(2)
    cfg.set_in_shift(False, True, 32).set_out_shift(True, True, 32)
    _install(host, 0, pack, cfg)

    tx = programs["transmit"]
    cfg = SMConfig.for_program(tx).set_clkdiv(2).set_tx_link()
    cfg.set_in_shift(False, False, 32).set_out_shift(False, True, 32)
    cfg.set_out_pins(0, 1).set_set_pins(24, 3).set_crc()
    _install(host, 1, tx, cfg)
    host.sm_set_pindirs(1, 1, 1)

    # Each item is an independent scalar in sensor units. No packed fields.
    average = 37
    fields = [value, 0, 275, 62, average, average, 1234, 72931,
              685 + 400, 57, 43]
    host.store_write(0, fields, wide=True)
    host.stream_tx(0, 0, len(fields), wide=True)
    sim.run(20)  # fill the first FIFO before the two programs start
    host.enable_in_sync(3)
    sim.run(2 * (9 + 124 * 16 + 800))
    return sim


def arm(sim, wrong=False):
    """Start RX in low idle. No host service until the recording is over."""
    host = sim.host
    programs = _load(host, wrong and ("in osr, 1\n    jmp y-- payload",
                                      "in null, 1\n    jmp y-- payload"))
    line = programs["manchester"]
    cfg = SMConfig.for_program(line).set_jmp_pin(0)
    cfg.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
    cfg.set_watchdog_ticks(line.public["timeout"], 24)
    _install(host, 0, line, cfg, line.public["begin"])

    frame = programs["frame"]
    cfg = SMConfig.for_program(frame).set_tx_link().set_crc()
    cfg.set_jmp_pin(24).set_sideset_pins(24)
    cfg.set_in_shift(False, True, 16).set_out_shift(True, False, 32)
    _install(host, 1, frame, cfg)

    wind = programs["wind"]
    cfg = SMConfig.for_program(wind).set_tx_link().set_jmp_pin(20)
    cfg.set_mov_status(False, 1)
    cfg.set_in_shift(False, True, 9).set_out_shift(True, False, 32)
    _install(host, 2, wind, cfg, wind.public["gate"])

    weather = programs["weather"]
    cfg = SMConfig.for_program(weather).set_tx_link()
    cfg.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
    _install(host, 3, weather, cfg)
    host.stream_rx(3, 0, RECORD_WORDS * CAPACITY)
    host.enable_in_sync(15)


def _reading(host, address):
    # Each field occupies its own slot. Lux uses a wide slot.
    low, device, average, gust, angle, rain, temp, humidity = host.store_read(address, 8)
    lux, = host.store_read(address + 8, 1, wide=True)
    uv, = host.store_read(address + 10, 1)
    row = dict(model="Cotech-367959", id=device, battery_ok=1-low,
               wind_dir_deg=angle, wind_avg_m_s=average/10,
               wind_max_m_s=gust/10, rain_mm=rain/10,
               temperature_F=(temp-400)/10, humidity=humidity)
    if uv <= 150:
        row.update(light_lux=lux, uvi=uv/10)
    row["mic"] = "CRC"
    return row


def receive(sim, cycles):
    """Direct StoreBus. Always spend exactly DRAIN extra clocks including I/O."""
    sim.run(cycles)
    sim.run(200)
    host = sim.host
    left, _ = host.stream_left(rx=True)
    host.stream_rx(3, 0, 0)
    count = (CAPACITY * RECORD_WORDS - left) // RECORD_WORDS
    rows = [_reading(host, i * RECORD_WORDS) for i in range(count)]
    sim.run((CAPACITY - count) * 28)
    return rows
