"""Philips temperature transceiver for the frozen Mimic direct-bus bench."""
from pathlib import Path

from mimic import regs
from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.sim import Sim

TX_HZ = 4_000
RX_HZ = 8_000
SERVICE = 2048
DRAIN = 1600

_SOURCE = Path(__file__).with_name("philips_aj3650.pio").read_text(encoding="utf-8")
_PROGRAMS = assemble(_SOURCE)


def _fault(old, new, name):
    """Assemble a one-instruction alternate from the same source."""
    if _SOURCE.count(old) != 1:
        raise ValueError("ambiguous fault location")
    return assemble(_SOURCE.replace(old, new))[name]


def _setup(host):
    if host.store_banks() != 0:
        raise RuntimeError("unexpected store bank selection")
    host.pio_compat(outputs=False)
    host.crc_config(0, 4, 9, init=1, residue=0)


def _load(host, sm, program, cfg):
    host.load_program(program, sm)
    host.sm_init(sm, cfg.set_clkdiv_int_frac(1))


def _left(program):
    return (SMConfig.for_program(program).set_in_shift(False, False, 32)
            .set_out_shift(False, False, 32))


def send(value, wrong=False):
    """Transmit one three-copy burst. Completion IRQ is sticky, pad stays low."""
    sim = Sim(store=True)
    host = sim.host
    _setup(host)
    composer = (_fault("set x, 0x12", "set x, 0x10", "compose")
                if wrong else _PROGRAMS["compose"])
    cfg = _left(composer).set_crc().set_set_pins(24, 3).set_in_pins(25)
    _load(host, 0, composer, cfg)
    pwm = _PROGRAMS["pwm"]
    cfg = _left(pwm).set_set_pins(0, 1).set_tx_link().set_mov_status(False, 1)
    _load(host, 1, pwm, cfg)
    host.sm_set_pindirs(1, 1, 1)
    host.put(0, round(10 * value) + 500)
    host.enable_in_sync(3)
    # Even the last possible falling edge has passed. Only poll for completion.
    sim.run(3900)
    for _ in range(300):
        if host.bus.read(regs.IRQ) & 128:
            return sim
    raise TimeoutError("missing end of burst")


def arm(sim, wrong=False):
    """Configure a fresh store-equipped Sim during low idle."""
    host = sim.host
    _setup(host)
    # WAIT begins one tick after the fall, so a 240-tick low stalls 239 times.
    p = _PROGRAMS["edges"]
    cfg = _left(p).set_jmp_pin(0).set_watchdog_ticks(p.public["boundary"], 239)
    _load(host, 0, p, cfg)
    p = _PROGRAMS["frame"]
    _load(host, 1, p, _left(p).set_in_pins(0).set_jmp_pin(17))
    p = _PROGRAMS["transpose"]
    cfg = (SMConfig.for_program(p).set_in_shift(False, False, 32)
           .set_out_shift(True, False, 32).set_tx_link().set_jmp_pin(21)
           .set_mov_status(False, 0).set_status_irq(4))
    _load(host, 2, p, cfg)
    p = _PROGRAMS["vote"]
    fields = (_fault("mov osr, !osr", "mov osr, osr", "fields")
              if wrong else _PROGRAMS["fields"])
    host.store_page(0, p)
    host.store_page(1, fields)
    cfg = (_left(p).set_tx_link().set_crc().set_jmp_pin(24)
           .set_sideset_pins(24).set_set_pins(27, 5))
    cfg.extctrl |= 1 << regs.EXTCTRL_PAGES_LSB
    _load(host, 3, p, cfg)
    host.enable_in_sync(15)
    sim.run(16)


def receive(sim, cycles):
    """Run the recording and exactly DRAIN extra clocks on the direct bus."""
    host = sim.host
    fields = []

    def service():
        # Both paths cost two clocks. Only complete validated fields reach RX3.
        if host.rx_empty(3):
            sim.run(1)
        else:
            fields.append(host.get(3))

    for _ in range(cycles // SERVICE):
        sim.run(SERVICE - 2)
        service()
    sim.run(cycles % SERVICE)
    sim.run(DRAIN - 16)
    for _ in range(8):
        service()

    it = iter(fields)
    return [dict(model="Philips-Temperature", channel=channel,
                 temperature_C=(temp - 500) / 10, battery_ok=healthy)
            for channel, temp, healthy in zip(it, it, it, strict=True)]
