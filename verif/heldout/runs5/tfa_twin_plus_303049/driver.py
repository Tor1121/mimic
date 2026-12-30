"""TFA Twin Plus on frozen Mimic. Direct register bus, fresh Sim per call."""
from pathlib import Path

from mimic import regs as R
from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.sim import Sim

TX_HZ = 16_000
RX_HZ = 32_000
RX_WORDS = 960
DRAIN = 4096
_SOURCE = Path(__file__).with_name("tfa_twin_plus_303049.pio").read_text(encoding="utf-8")


def _programs(fault=None):
    source = _SOURCE
    if fault == "tx":
        source = source.replace("mov x, !null", "set x, 0", 1)
    if fault == "rx":
        source = source.replace("mov x, !x\n    in x, 1\n    push",
                                "mov x, x\n    in x, 1\n    push")
    return assemble(source)


def _init(host, programs, names):
    if host.store_banks() != 0:
        raise RuntimeError("expected all store users in lower half")
    for sm, name in enumerate(names):
        program = programs[name]
        cfg = SMConfig.for_program(program)
        cfg.set_clkdiv_int_frac(1, 0)
        cfg.set_in_shift(name != "match_rows", False, 32)
        cfg.set_out_shift(True, False, 32)
        cfg.set_tx_link(sm != 0)
        if name == "emit_ppm":
            cfg.set_set_pins(0, 1).set_mov_status(False, 1)
        elif name == "gaps":
            cfg.set_jmp_pin(0)
        elif name == "match_rows":
            cfg.set_set_pins(27, 5).set_wrap(0, 31)
            cfg.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
            host.store_page(0, program)
            host.store_page(1, programs["fields"])
        host.load_program(program, sm)
        host.sm_init(sm, cfg)


def send(value, wrong=False):
    """Send one temperature/humidity burst, varying the logical sensor ID."""
    sim = Sim()
    host = sim.host
    _init(host, _programs("tx" if wrong else None),
          ("compose", "repeat_sum", "emit_ppm"))
    for field in (value, -123, 57):
        host.put(0, field & 0xffffffff)
    host.set_enabled(7)
    # Poll only the completion latch. PIO drives the entire burst, including
    # the final space, then parks low indefinitely even without a host.
    while not host.bus.read(R.IRQ) & 1:
        pass
    return sim


def arm(sim, wrong=False):
    """Arm in idle. The only writer of the data stream is the field extractor."""
    host = sim.host
    _init(host, _programs("rx" if wrong else None),
          ("gaps", "collect", "verify_sum", "match_rows"))
    host.stream_rx(3, 64, RX_WORDS)
    host.set_enabled(15)


def _signed(word):
    return word - 65536 if word & 32768 else word


def receive(sim, cycles):
    """Run the recording and a constant 4096-clock drain on Sim's direct bus."""
    host = sim.host
    sim.run(cycles)
    sim.run(DRAIN - 4 - 2 * RX_WORDS)
    left, _ = host.stream_left(rx=True)
    host.bus.write(R.STREAM_RX, 0)
    words = host.store_read(64, RX_WORDS - left)
    sim.run(2 * left)
    readings = []
    for i in range(0, len(words), 5):
        channel, sensor, ok, tenths, humidity = words[i:i+5]
        readings.append(dict(model="TFA-TwinPlus", id=sensor, channel=channel,
                             battery_ok=ok, temperature_C=_signed(tenths) / 10,
                             humidity=_signed(humidity), mic="CHECKSUM"))
    return readings
