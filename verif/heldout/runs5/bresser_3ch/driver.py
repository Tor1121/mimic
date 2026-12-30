"""Bresser-3CH on the frozen direct-bus, store-equipped Mimic bench."""

from pathlib import Path

from mimic import regs as R
from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.sim import Sim


TX_HZ = 32_000
RX_HZ = 80_000
SERVICE = 1024
READOUT = 24
DRAIN = 5120 + READOUT

_SOURCE = Path(__file__).with_name("bresser_3ch.pio").read_text(encoding="utf-8")
_PROGRAMS = assemble(_SOURCE)
_PROGRAMS["compose_bad"] = assemble(_SOURCE.replace(
    "mov x, ~x\n    push", "mov x, x\n    push", 1))["compose"]
_PROGRAMS["verify_bad"] = assemble(_SOURCE.replace(
    "mov y, osr\n    jmp x!=y retry", "mov y, ~osr\n    jmp x!=y retry", 1))["verify_sum"]
_PAGES = ("hunt", "payload", "trailer_byte", "boundary",
          "verify_sum", "limits", "edges", "fields")


def _setup(sim):
    host = sim.host
    host.pio_compat(outputs=False)
    if host.store_banks() != 0:
        raise RuntimeError("unexpected store bank selection")
    return host


def _load(host, sm, name, initial=0, paged=False):
    program = _PROGRAMS[name]
    cfg = SMConfig.for_program(program)
    cfg.set_clkdiv_int_frac(1).set_in_shift(False, False, 32)
    cfg.set_out_shift(False, False, 32).set_tx_link(sm != 0)
    if paged:
        cfg.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
        cfg.set_set_pins(27, 5).set_wrap(0, 31)
    if name == "waveform":
        cfg.set_sideset_pins(0).set_mov_status(False, 1)
    if name == "widths":
        cfg.set_jmp_pin(0).set_in_pins(0)
    if name == "copies":
        cfg.set_jmp_pin(20)  # IRQ4
    host.load_program(program, sm)
    host.sm_init(sm, cfg, initial)


def send(value, wrong=False):
    """Send one burst. The completion IRQ follows the final 50 ms low."""
    sim = Sim(store=True)
    host = _setup(sim)
    _load(host, 0, "compose_bad" if wrong else "compose")
    _load(host, 1, "waveform")
    host.sm_set_pindirs(1, 1, 1)
    for field in (value, 2, 1600, 55):
        host.put(0, field)
    host.enable_in_sync(3)
    sim.run(5000)
    for _ in range(3000):
        if host.bus.read(R.IRQ) & 1:
            return sim
    raise RuntimeError("transmit completion timeout")


def arm(sim, wrong=False):
    """Prepare a fresh, undriven receiver during low idle."""
    host = _setup(sim)
    for page, name in enumerate(_PAGES):
        if wrong and name == "verify_sum":
            name = "verify_bad"
        host.store_page(page, _PROGRAMS[name])
    _load(host, 0, "widths")
    _load(host, 1, "hunt", _PROGRAMS["hunt"].public["restart_sync"], paged=True)
    _load(host, 2, "copies")
    _load(host, 3, "verify_bad" if wrong else "verify_sum", paged=True)
    host.enable_in_sync(15)


def _readout(sim, readings):
    """One fixed 24-clock service slot, including the idle path."""
    host = sim.host
    if not host.bus.read(R.IRQ) & 1:
        sim.run(READOUT - 1)
        return
    words = []
    for i in range(6):
        if i == 4:
            host.bus.write(R.IRQ, 1)
            sim.run(8)
            if not host.bus.read(R.IRQ) & 2:
                raise RuntimeError("missing second field group")
        if host.rx_empty(3):
            raise RuntimeError("incomplete field transfer")
        words.append(host.get(3))
    host.bus.write(R.IRQ, 2)
    sensor, battery, button, channel, raw, humidity = words
    readings.append(dict(model="Bresser-3CH", id=sensor, channel=channel,
                         battery_ok=battery, button=button,
                         temperature_F=(raw - 900) / 10, humidity=humidity,
                         mic="CHECKSUM"))


def receive(sim, cycles):
    """Run the whole recording and exactly DRAIN more direct-bus clocks."""
    readings = []
    for _ in range(cycles // SERVICE):
        sim.run(SERVICE - READOUT)
        _readout(sim, readings)
    sim.run(cycles % SERVICE + DRAIN - READOUT)
    _readout(sim, readings)
    return readings
