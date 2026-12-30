"""One decoded copy per row. See REPORT.md for the direct-bus contract."""
from pathlib import Path

from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.sim import Sim


TX_HZ = 100_000
RX_HZ = 100_000
DRAIN = 4096
POLL = 512
MODEL = "Maverick-ET73x"

# Device constants only, independent of all fields. Index 23 is
# the first key. The identity SM counts DOWN through this table.
_KEYS = (
    0x3331, 0x6662, 0xCCC4, 0x89A9, 0x0373, 0x06E6, 0x0DCC, 0x1B98,
    0x3730, 0x6E60, 0xDCC0, 0xA9A1, 0x4363, 0x86C6, 0x1DAD, 0x3B5A,
    0x76B4, 0xED68, 0xCAF1, 0x85C3, 0x1BA7, 0x374E, 0x6E9C, 0xDD38,
)


def _setup(host, sending, wrong):
    source = Path(__file__).with_name("maverick_et73x.pio").read_text("utf8")
    if wrong:
        # Complement only the body copy sent to the identity engine.
        op = "mov osr, isr" if sending else "mov y, osr"
        label = ".program tx_fields" if sending else ".program rx_fields"
        before, after = source.split(label)
        source = before + label + after.replace(op, op.replace(", ", ", !"), 1)
    programs = assemble(source)
    if host.store_banks() != 0:
        raise RuntimeError("expected all store users in the lower bank")
    host.store_write(0, _KEYS)
    host.crc_config(0, 16, 1)
    names = (("tx_fields", "tx_frame", "tx_wire") if sending else
             ("rx_wire", "rx_frame", "rx_fields"))
    for sm, name in enumerate((*names, "identity")):
        prog = programs[name]
        conf = SMConfig.for_program(prog)
        conf.set_clkdiv_int_frac(1).set_in_shift(False, False, 32)
        conf.set_out_shift(False, name == "tx_wire", 26 if name == "tx_wire" else 32)
        if name == "identity":
            conf.set_crc().set_set_pins(24, 3).set_in_pins(16).set_jmp_pin(16)
        elif name == "tx_wire":
            conf.set_tx_link().set_set_pins(0, 1)
        elif name == "tx_frame":
            conf.set_tx_link()
        elif name == "rx_wire":
            conf.set_jmp_pin(0).set_watchdog_ticks(prog.public["timeout"], 361)
        elif name == "rx_frame":
            conf.set_tx_peek().set_in_pins(22).set_jmp_pin(20)
            conf.set_mov_status(False, 0).set_status_irq(7)
        else:
            conf.set_in_pins(25).set_tx_link(name == "rx_fields")
        host.load_program(prog, sm)
        host.sm_init(sm, conf)
    host.look_up(3)


def send(value, wrong=False):
    """Supply four logical quantities to SM0. No service after enable."""
    sim = Sim()
    host = sim.host
    _setup(host, True, wrong)
    for field in (0x1234, 2, value + 532, 25 + 532):
        host.put(0, field)
    host.sm_set_pindirs(2, 1, 1)     # reset output is low
    host.enable_in_sync(15)
    # Fixed recording window. SM2 holds low forever after its final bit.
    sim.run(2058 + 52 * 4 * 23 + 5000)
    return sim


def arm(sim, wrong=False):
    """Arm on low idle. Every physical pad direction stays at reset."""
    host = sim.host
    _setup(host, False, wrong)
    host.put(1, 0xFA8)
    host.enable_in_sync(15)


def receive(sim, cycles):
    """Run cycles + DRAIN clocks, including fixed two-clock direct bus slots."""
    host = sim.host
    fields = []
    slots, rest = divmod(cycles + DRAIN, POLL)
    for _ in range(slots):
        sim.run(POLL - 2)
        if host.rx_empty(2):
            sim.run(1)
        else:
            fields.append(host.get(2))
    sim.run(rest)
    # SM2 has already separated the fields, including the recovered ID.
    rows = []
    for i in range(0, len(fields), 4):
        state, first, second, ident = fields[i:i+4]
        rows.append(dict(model=MODEL, id=ident,
                         status={2: "default", 7: "init"}.get(state, "unknown"),
                         temperature_1_C=first - 532, temperature_2_C=second - 532))
    return rows
