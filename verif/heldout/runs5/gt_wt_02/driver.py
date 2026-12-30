"""GT-WT02 on the direct, store-equipped Mimic simulation bus."""

from pathlib import Path

from mimic import regs as R
from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.sim import Sim

TX_HZ = 10_000
RX_HZ = 32_000
DRAIN_CLOCKS = 6144
_FIELDS = 6
_PAGES = ("collect", "alignrow", "selectrow", "temperature",
          "limits", "humidity", "report")


def _programs(fault=None):
    source = Path(__file__).with_name("gt_wt_02.pio").read_text(encoding="utf-8")
    if fault == "tx":
        source = source.replace("mov y, !null         ; TX fault site", "mov y, null")
    if fault == "rx":
        source = source.replace("mov x, !x             ; RX fault site", "mov x, x")
    return assemble(source)


def _setup(host):
    host.pio_compat(outputs=False)
    host.bus.write(R.INPUT_SYNC_BYPASS, 0)
    if host.store_banks() != 0:
        raise RuntimeError("initial bank selection failed")


def _config(program, *, right=False, link=False):
    cfg = SMConfig.for_program(program)
    cfg.set_clkdiv_int_frac(1, 0)
    cfg.set_in_shift(False, False, 32)
    cfg.set_out_shift(right, False, 32)
    cfg.set_tx_link(link)
    return cfg


def send(value, wrong=False):
    """Send ID value, good battery, no button, channel 2, -4.2 C, 55%."""
    sim = Sim(store=True)
    host = sim.host
    _setup(host)
    programs = _programs("tx" if wrong else None)
    builder, sender = programs["compose"], programs["emit"]
    host.load_program(builder, 0)
    host.sm_init(0, _config(builder, right=True))
    host.load_program(sender, 1)
    cfg = _config(sender, link=True)
    cfg.set_set_pins(0, 1).set_mov_status(False, 1)
    host.sm_init(1, cfg)
    host.sm_set_pindirs(1, 1, 1)
    for field in (value, -42 & 0xffffffff, 55):
        host.put(0, field)
    host.enable_in_sync(3)

    # Completion is signalled by the program. Reading IRQ never clocks
    # data into the machines or changes any pin. Include all bus clocks.
    sim.run(4000)
    for _ in range(2000):
        if host.bus.read(R.IRQ) & 1:
            return sim
    raise TimeoutError("transmitter did not finish")


def arm(sim, wrong=False):
    """Start listening to pad 0 with one six-word result buffer."""
    host = sim.host
    _setup(host)
    programs = _programs("rx" if wrong else None)
    for number, name in enumerate(_PAGES):
        host.store_page(number, programs[name])
    # Page images stay in bank 0. Results and subsequent host reads use 1.
    if host.store_banks(host=1, rx=1) != 5:
        raise RuntimeError("result bank selection failed")
    for sm, name in enumerate(("gaps", "collect", "verify", "selectrow")):
        program = programs[name]
        host.load_program(program, sm)
        cfg = _config(program, right=sm in (1, 2), link=sm != 0)
        if sm in (1, 3):
            cfg.set_wrap(0, 31).set_set_pins(27, 5)
            cfg.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
            cfg.set_mov_status(False, 0).set_status_irq(4 if sm == 1 else 5)
            cfg.set_jmp_pin(16 if sm == 1 else 19)
        else:
            cfg.set_jmp_pin(0)
        host.sm_init(sm, cfg)
    host.stream_rx(3, 0, _FIELDS)
    host.enable_in_sync(15)


def _reading(identity, good, button, channel, tenths, humidity):
    """Convert six separate field words into the published units."""
    if tenths >= 2048:
        tenths -= 4096
    return dict(model="GT-WT02", id=identity, battery_ok=good, button=button,
                channel=channel + 1, temperature_C=tenths / 10,
                humidity={10: 0, 110: 100}.get(humidity, humidity),
                mic="CHECKSUM")


def receive(sim, cycles):
    """Run every sample and exactly DRAIN_CLOCKS more, including readout."""
    host = sim.host
    results = []
    # Every 512 clocks, inspect only the result stream's RUN bit. The
    # stream stops itself after the sixth field. A read of STREAM_RX
    # costs one clock. When complete, STORE_PTR and six STORE_DATA
    # reads cost 14 more, then one write arms the next transfer.
    blocks, remainder = divmod(cycles, 512)
    for _ in range(blocks + DRAIN_CLOCKS // 512):
        sim.run(496)
        _, running = host.stream_left(rx=True)
        if running:
            sim.run(15)
        else:
            results.append(_reading(*host.store_read(0, _FIELDS)))
            host.stream_rx(3, 0, _FIELDS)
    sim.run(remainder)
    return results
