"""Direct-bus Sim driver. See REPORT.md for units and the FIFO contract."""

from pathlib import Path

from mimic import regs
from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.sim import Sim

TX_HZ = 20_000
RX_HZ = 40_000
DRAIN = 4096
_POLL = 512
_SOURCE = Path(__file__).with_name("acurite_th.pio").read_text(encoding="utf-8")


def _load(host, names, mutation):
    source = _SOURCE
    if mutation:
        original, changed = mutation
        source = source.replace(original, changed, 1)
    programs = assemble(source)
    if host.store_banks() != 0:
        raise RuntimeError("unexpected store bank on fresh chip")
    for sm, name in enumerate(names):
        program = programs[name]
        cfg = SMConfig.for_program(program).set_clkdiv_int_frac(1)
        cfg.set_in_shift(False, False, 32)
        cfg.set_out_shift(name in ("frame", "validate"), False, 32)
        if sm:
            cfg.set_tx_link()
        if name == "emit":
            cfg.set_set_pins(0, 1)
        if name == "classify":
            cfg.set_jmp_pin(0)
        host.load_program(program, sm)
        host.sm_init(sm, cfg)


def send(value, wrong=False):
    """Send one temperature/humidity reading with the supplied logical ID."""
    sim = Sim(store=True)
    host = sim.host
    fault = ("mov isr, !x", "mov isr, x") if wrong else None
    _load(host, ("compose", "append_sum", "emit"), fault)
    for field in (value, 2, -123, 54):
        host.put(0, field & 0xffffffff)
    host.enable_in_sync(0b111)
    # Even forty zeros plus the terminating mark and idle take 110.5 ms.
    # Read completion only. The program itself times every mark and space.
    sim.run(2200)
    for _ in range(1200):
        if host.bus.read(regs.IRQ) & 1:
            return sim
    raise TimeoutError("no PIO completion")


def arm(sim, wrong=False):
    """Set up the four-stage receive chain during low idle."""
    fault = ("mov x, !y", "mov x, y") if wrong else None
    _load(sim.host, ("classify", "frame", "validate", "fields"), fault)
    sim.host.enable_in_sync(0b1111)


def receive(sim, cycles):
    """Consume exactly cycles + DRAIN clocks, including direct bus reads."""
    host = sim.host
    words = []
    # Six attempts in twelve clocks per service slot, with idle padding.
    # Only SM3's decoded fields reach the host. A full FIFO stalls SM3.

    def service_block():
        sim.run(_POLL - 12)
        for _ in range(6):
            if host.rx_empty(3):
                sim.run(1)
            else:
                words.append(host.get(3))

    blocks, remainder = divmod(cycles, _POLL)
    for _ in range(blocks):
        service_block()
    sim.run(remainder)
    for _ in range(DRAIN // _POLL):
        service_block()

    readings = []
    for offset in range(0, len(words), 5):
        sensor, status, battery, temp, rh = words[offset:offset + 5]
        tenths = int.from_bytes(temp.to_bytes(4, "little"), "little", signed=True)
        readings.append(dict(model="Acurite-609TXC", id=sensor, battery_ok=battery,
                             status=status, temperature_C=tenths / 10,
                             humidity=rh, mic="CHECKSUM"))
    return readings
