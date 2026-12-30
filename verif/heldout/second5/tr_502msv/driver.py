"""TR-502MSV on the direct register bus of a fresh, store-enabled Sim."""

from pathlib import Path

from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.sim import Sim


TX_HZ = 50_000
RX_HZ = 100_000
DRAIN = 8_500
_SERVICE = 8_192
_SOURCE = Path(__file__).with_name("tr_502msv.pio").read_text(encoding="utf-8")
_SOCKETS = ("1", "ALL", "3", "ALL", "2", "ALL", "4", "ALL")
_COMMANDS = ("OFF", "BRIGHT", "ON", "DIM")


def _programs(host, fault=None):
    source = _SOURCE
    if fault:
        old, new = fault
        if source.count(old) != 1:
            raise ValueError("ambiguous PIO mutation")
        source = source.replace(old, new)
    programs = assemble(source)
    if host.store_banks() != 0:
        raise RuntimeError("unexpected bank selection on a fresh chip")
    host.crc_config(0, 2, 1)
    return programs


def _load(host, sm, program):
    host.load_program(program, sm)
    return (SMConfig.for_program(program).set_clkdiv_int_frac(1, 0)
            .set_in_shift(False, False, 32).set_out_shift(False, False, 32))


def send(value, wrong=False):
    """One DIM for socket '2'. Only the logical ID goes into the FIFO."""
    if not 0 <= value < 4096:
        raise ValueError("expected a 12-bit ID")
    sim = Sim(store=True)
    h = sim.host
    programs = _programs(h, wrong and ("in pins, 1         ; check A",
                                      "in x, 1            ; check A"))
    frame = _load(h, 0, programs["build_frame"])
    frame.set_crc().set_set_pins(24, 3).set_in_pins(25)
    frame.set_out_shift(True, False, 32)
    h.sm_init(0, frame)
    pwm = _load(h, 1, programs["drive_pwm"])
    h.sm_init(1, pwm.set_tx_link().set_set_pins(0, 1))
    h.put(0, value)
    h.enable_in_sync(3)
    # Fixed observation horizon. The machine parks low on its own.
    sim.run(31 + 20 * 107 + 37 + 4500)
    return sim


def arm(sim, wrong=False):
    """Call once during low idle. The first mark may start immediately."""
    h = sim.host
    programs = _programs(h, wrong and ("mov osr, y", "mov osr, !y"))
    qualify = _load(h, 0, programs["qualify"])
    h.sm_init(0, qualify.set_jmp_pin(0))
    collect = _load(h, 1, programs["collect"])
    collect.set_in_pins(16).set_jmp_pin(17)
    collect.set_watchdog_ticks(programs["collect"].public["gap"], 999)
    h.sm_init(1, collect)
    unpack = _load(h, 2, programs["unpack"])
    unpack.set_tx_link().set_crc().set_set_pins(24, 3).set_jmp_pin(24)
    h.sm_init(2, unpack)
    h.enable_in_sync(7)
    sim.run(5)


def _service(sim, words):
    # Exactly eight direct-bus clocks. No other reader of SM2's RX FIFO.
    for _ in range(4):
        if sim.host.rx_empty(2):
            sim.run(1)
        else:
            words.append(sim.host.get(2))


def receive(sim, cycles):
    """Run the recording and exactly DRAIN additional clocks, readout included."""
    words = []
    blocks, tail = divmod(cycles, _SERVICE)
    for _ in range(blocks):
        sim.run(_SERVICE - 8)
        _service(sim, words)
    sim.run(tail)
    # Cover even a final mark ending at the recording boundary.
    _service(sim, words)
    sim.run(DRAIN - 16)
    _service(sim, words)
    fields = iter(words)
    return [dict(model="TR-502MSV", id=ident, socket_id=_SOCKETS[socket],
                 command=_COMMANDS[action], mic="CHECKSUM")
            for ident, socket, action in zip(fields, fields, fields, strict=True)]
