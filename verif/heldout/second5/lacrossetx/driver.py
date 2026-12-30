"""LaCrosse TX. Use the direct bus of the frozen, store-equipped Sim."""
from ctypes import c_float
from pathlib import Path

from mimic import regs as R
from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.sim import Sim

TX_HZ = 20_000
RX_HZ = 80_000
RX_INTERVAL = 1024
# Last mark, gap watchdog, checksum, parity, worst case BCD, page changes.
RX_SETTLE = 3072
# Four two-clock FIFO service slots after settling.
DRAIN = RX_SETTLE + 8


def _programs(host, mutation):
    source = Path(__file__).with_name("lacrossetx.pio").read_text(encoding="utf-8")
    if mutation:
        old, new = mutation
        if source.count(old) != 1:
            raise ValueError("ambiguous PIO mutation")
        source = source.replace(old, new)
    host.pio_compat(outputs=False)
    host.bus.write(R.INPUT_SYNC_BYPASS, 0)
    host.crc_config(0, width=1, poly=1)
    return assemble(source)


def _banks(host, upper=0):
    if host.store_banks(host=upper, pages=upper) != 9 * upper:
        raise RuntimeError("STORE_BANK selection failed")


def _install(host, index, program, *, right=False, threshold=32, auto=False,
             jmp=0, crc=False, pages=False, pwm=False, watchdog=False):
    c = SMConfig.for_program(program).set_clkdiv_int_frac(1)
    c.set_out_shift(right, auto, threshold).set_in_shift(False, False, 32)
    c.set_jmp_pin(jmp).set_tx_link(index > 0)
    if crc:
        c.set_crc().set_set_pins(24, 1).set_in_pins(25)
    if pwm:
        c.set_set_pins(0, 1)
    if watchdog:
        c.set_watchdog_ticks(program.public["boundary"], 235)
    if pages:
        c.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
        c.set_set_pins(27, 5).set_wrap(0, 31)
    host.load_program(program, index)
    host.sm_init(index, c)


def send(value, wrong=False):
    """Send ID value twice at 24.2 C. Return the uncut, low-ended trace."""
    sim = Sim(store=True)
    h = sim.host
    p = _programs(h, ("in pins, 1", "in null, 1") if wrong else None)
    _banks(h)
    _install(h, 0, p["compose"], right=True, jmp=16, crc=True)
    _install(h, 1, p["sum_tx"], right=True, threshold=20, jmp=17)
    _install(h, 2, p["pwm"], threshold=20, auto=True, jmp=18, pwm=True)
    h.put(0, value)
    h.put(0, 0x742)
    h.enable_in_sync(7)
    # Only observe completion. No host write or timing input after enable.
    for _ in range(6000):
        if h.bus.read(R.IRQ) & 8:
            return sim
    raise TimeoutError("missing TX completion IRQ")


def arm(sim, wrong=False):
    """Set up during low idle. No pad direction instruction on the RX path."""
    h = sim.host
    mutation = ("set y, 10           ; expected header", "set y, 11")
    p = _programs(h, mutation if wrong else None)
    _banks(h, 1)
    for page, name in enumerate(("classify", "decimal_value", "publish")):
        h.store_page(page, p[name])
    _install(h, 0, p["slice_pwm"], watchdog=True)
    _install(h, 1, p["sum_rx"], right=True)
    _install(h, 2, p["verify_rx"], jmp=24, crc=True)
    _install(h, 3, p["classify"], jmp=20, pages=True)
    h.enable_in_sync(15)
    sim.run(3)


def _reading(kind, ident, amount):
    if kind == 10:
        return dict(model="LaCrosse-TX5U", id=ident, rain_raw=amount,
                    rain_in=round(c_float(amount * c_float(0.0105).value).value, 3), mic="PARITY")
    if kind == 14:
        return dict(model="LaCrosse-TX", id=ident, humidity=amount / 10, mic="PARITY")
    return dict(model="LaCrosse-TX", id=ident, temperature_C=(amount - 500) / 10,
                mic="PARITY")


def receive(sim, cycles):
    """Run the complete recording then use exactly DRAIN direct-bus clocks."""
    words = []

    def service():
        # A direct FSTAT read plus a direct RXF read or one idle clock.
        if sim.host.rx_empty(3):
            sim.run(1)
        else:
            words.append(sim.host.get(3))

    blocks, remainder = divmod(cycles, RX_INTERVAL)
    for _ in range(blocks):
        sim.run(RX_INTERVAL - 2)
        service()
    sim.run(remainder + RX_SETTLE)
    for _ in range(4):
        service()
    if len(words) % 3:
        raise RuntimeError("incomplete chip output")
    return [_reading(*words[i:i+3]) for i in range(0, len(words), 3)]
