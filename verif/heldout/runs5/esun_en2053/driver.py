"""Esun EN2053 on the frozen direct-bus Mimic bench."""
from pathlib import Path

from mimic import regs as R
from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.sim import Sim

TX_HZ = 250_000
RX_HZ = 100_000
PROBE_2_F = 72
SERVICE = 2048
DRAIN = 4096
_SOURCE = Path(__file__).with_name("esun_en2053.pio").read_text(encoding="utf-8")


def _setup(sim, sending, wrong):
    src = _SOURCE
    if wrong:
        # One instruction per control. No change to data or bench.
        if sending:
            src = src.replace("mov y, !y\n    in null, 1", "mov y, y\n    in null, 1")
        else:
            src = src.replace("set y, 3\n    jmp x!=y fetch_row",
                              "set y, 2\n    jmp x!=y fetch_row")
    p = assemble(src)
    h = sim.host
    h.pio_compat(outputs=False)
    if h.store_banks() != 0:
        raise RuntimeError("store bank selection failed")
    h.crc_config(0, 1, 1, init_ones=True)
    if sending:
        names = ("pack_fields", "integrity", "copies", "ppm_send")
    else:
        names = ("ppm_read", "integrity", "validate", "unpack_fields")
        for page, name in enumerate(("validate", "compare_rows", "save_row", "publish"), 1):
            h.store_page(page, p[name])

    for sm, name in enumerate(names):
        prog = p[name]
        h.load_program(prog, sm)
        cfg = SMConfig.for_program(prog)
        cfg.set_clkdiv_int_frac(1).set_in_shift(False, False, 32)
        cfg.set_out_shift(True, False, 32)
        if sm in (1, 2) or (sending and sm == 3):
            cfg.set_tx_link()
        if sm == 1:
            cfg.set_crc().set_set_pins(24, 1).set_in_pins(25)
        elif sending and sm == 3:
            cfg.set_set_pins(0, 1).set_out_shift(False, False, 32)
        elif not sending and sm == 0:
            cfg.set_in_pins(0).set_jmp_pin(0)
        elif not sending and sm == 2:
            cfg.set_set_pins(27, 5).set_wrap(0, 31)
            cfg.set_jmp_pin(20).set_mov_status(False, 0).set_status_irq(5)
            cfg.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
        elif not sending and sm == 3:
            cfg.set_in_pins(17).set_in_shift(True, False, 32)
        h.sm_init(sm, cfg)


def send(value, wrong=False):
    """Send one burst and stop the bench at the chip's completion flag."""
    sim = Sim(store=True)
    _setup(sim, True, wrong)
    h = sim.host
    h.sm_set_pindirs(3, 1, 1)
    h.put(0, value)
    h.put(0, PROBE_2_F)
    h.enable_in_sync(15)
    for _ in range(TX_HZ):
        if h.bus.read(R.IRQ) & 2:
            return sim
    raise TimeoutError("no TX completion within a second")


def arm(sim, wrong=False):
    """Arm a fresh Sim during low idle."""
    _setup(sim, False, wrong)
    h = sim.host
    h.put(3, 0xFD6)  # protocol's absent-probe code, compared on SM3
    h.look_up(2, writes=True)
    h.enable_in_sync(15)


def receive(sim, cycles):
    """Run the whole input plus DRAIN clocks, including every read."""
    h = sim.host
    fields = []

    def drain_pair():
        for _ in range(2):
            if h.rx_empty(3):
                sim.run(1)
            else:
                fields.append(h.get(3))

    chunks, rest = divmod(cycles, SERVICE)
    for _ in range(chunks):
        sim.run(SERVICE - 4)
        drain_pair()
    sim.run(rest + DRAIN - 4)
    drain_pair()

    readings = []
    for second, first in zip(fields[::2], fields[1::2]):
        reading = {"model": "Esun-EN2053", "mic": "CHECKSUM"}
        if first != 0xFFFFFFFF:
            reading["temperature_1_F"] = first
        if second != 0xFFFFFFFF:
            reading["temperature_2_F"] = second
        readings.append(reading)
    return readings
