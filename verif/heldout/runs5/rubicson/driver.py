"""Rubicson over Mimic's direct StoreBus. Use a fresh chip per recording."""
from pathlib import Path

from mimic import regs as R
from mimic.asm import assemble, assemble_one
from mimic.host import SMConfig
from mimic.sim import Sim

TX_HZ = 16_000
RX_HZ = 40_000
DRAIN = 4096
SERVICE = 256


def _programs(host, mutation=None):
    host.pio_compat(outputs=False)
    host.crc_config(0, 8, 0x31, init=0x6C)
    programs = assemble(Path(__file__).with_name("rubicson.pio").read_text())
    if mutation:
        program, label, instruction = mutation
        p = programs[program]
        replacement = assemble_one(".program fault\n" + instruction)
        p.instructions[p.public[label]] = replacement.instructions[0]
    return programs


def _config(host, sm, program):
    host.load_program(program, sm)
    cfg = SMConfig.for_program(program)
    cfg.set_clkdiv_int_frac(1)
    cfg.set_in_shift(False, False, 32)
    return cfg.set_out_shift(True, False, 32)


def send(value, wrong=False):
    """One temperature burst. The only varying input is the logical ID."""
    sim = Sim(store=True)
    host = sim.host
    mutation = ("emit", "tx_fault", ".side_set 1\nnop side 0")
    programs = _programs(host, mutation if wrong else None)
    if host.store_banks() != 0:
        raise RuntimeError("store bank setup failed")
    host.sm_init(0, _config(host, 0, programs["compose"]))
    cfg = _config(host, 1, programs["emit"])
    cfg.set_crc().set_tx_link().set_mov_status(False, 1)
    cfg.set_sideset_pins(0).set_set_pins(24, 2).set_out_shift(False, False, 32)
    host.sm_init(1, cfg)
    host.sm_set_pindirs(1, 1, 1)
    for field in (value, 1, 3, 215):
        host.put(0, field)
    host.set_enabled(3)
    # No host actions control a pin. Wait for PIO's end-of-burst flag.
    sim.run(9600)
    for _ in range(16000):
        if host.bus.read(R.IRQ) & 1:
            # The asserting clock and the read that saw it are already low.
            sim.run(TX_HZ // 20 - 2)
            return sim
    raise TimeoutError("no end-of-burst IRQ")


def _paged(host, sm, program):
    cfg = _config(host, sm, program)
    cfg.set_set_pins(27, 5).set_tx_link()
    cfg.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    # All pages start at zero and transfer control explicitly.
    return cfg.set_wrap(0, 31)


def arm(sim, wrong=False):
    """Install the gap, CRC, matching and field machines in low idle."""
    host = sim.host
    mutation = ("fields", "rx_fault", "mov osr, !isr")
    programs = _programs(host, mutation if wrong else None)
    if host.store_banks(rx=1) != 4:
        raise RuntimeError("page bank setup failed")
    for page, name in enumerate(("payload", "residue", "count_rows",
                                 "log_row", "winner")):
        host.store_page(page, programs[name])
    if host.store_banks(host=1, rx=1) != 5:
        raise RuntimeError("log bank setup failed")
    host.store_write(1022, [0, 0])

    cfg = _config(host, 0, programs["gaps"])
    host.sm_init(0, cfg.set_jmp_pin(0).set_fifo_join("rx"))
    cfg = _paged(host, 1, programs["payload"])
    host.sm_init(1, cfg.set_crc().set_sideset_pins(24).set_jmp_pin(24))
    cfg = _paged(host, 2, programs["count_rows"])
    cfg.set_mov_status(False, 0).set_status_irq(4).set_jmp_pin(21)
    host.sm_init(2, cfg)
    cfg = _config(host, 3, programs["fields"])
    host.sm_init(3, cfg.set_out_shift(False, False, 32).set_in_pins(18))
    host.look_up(2, writes=True)
    host.set_enabled(15)


def receive(sim, cycles):
    """Run exactly cycles + DRAIN clocks, including direct bus reads."""
    host = sim.host
    words = []
    slots, remainder = divmod(cycles + DRAIN, SERVICE)

    for _ in range(slots):
        sim.run(SERVICE - 2)
        if host.rx_empty(3):
            sim.run(1)
        else:
            words.append(host.get(3))
    sim.run(remainder)
    readings = []
    for i in range(0, len(words), 4):
        device, battery, channel_code, tenths = words[i:i + 4]
        if tenths >= 2**31:
            tenths -= 2**32
        readings.append(dict(model="Rubicson-Temperature", id=device,
                             channel=channel_code + 1, battery_ok=battery,
                             temperature_C=tenths / 10, mic="CRC"))
    return readings
