"""Compile short held-out examples to SPI register writes on the PC."""
import importlib.util
from pathlib import Path
from mimic import regs as R
from mimic.asm import assemble
from mimic.sim import Sim

ROOT = Path(__file__).resolve().parents[4] / 'verif/heldout'
HZ = 40_000_000

# name: source directory, observed bits, observation us, external wiring
CASES = {
    'aud': ('runs/aud', 63, 24, 0),
    'tdm': ('runs/tdm_audio', 7, 60, 0),
    'flexray': ('runs2/flexray', 3, 110, 255),
    'dual': ('runs3/tlc5620', 31, 200, 0),
    'xy': ('runs/xy2-100', 15, 55, 0),
    'nec': ('runs/ir_irmp', 1, 73000, 255),
    'microwire': ('runs3/microwire', 7, 60, 0),
    'miller': ('runs3/miller', 1, 60, 255),
    'tlc': ('runs3/tlc5620', 15, 25, 0),
    'caliper': ('runs3/caliper', 3, 2000, 0),
}


def configure(name, h):
    folder = ROOT / CASES[name][0]
    spec = importlib.util.spec_from_file_location('driver', folder / 'driver.py')
    d = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(d)
    p = assemble(next(folder.glob('*.pio')).read_text())
    if name == 'aud':
        d.AudTx(h, data=0, ck=4, audck_hz=1e6).branch(0x12345678)
    elif name == 'nec':
        d.IrTx(h, 0, p, 0, HZ).send('NEC', 1, 2)
    elif name == 'tdm':
        d.TdmTx(h, 0, 0, 1, 2, 16, 16, clkdiv=20).send_frame([123, 456])
    elif name == 'flexray':
        d.FlexRayTx(h, 0, 0, bitrate=2500000).send([d.header(1, 0, 0)])
    elif name == 'caliper':
        d.Caliper(h, 0, p['caliper'], 0, 1, 123, 456)
    elif name == 'microwire':
        d.Microwire(h, 0, p['microwire']).transfer(0x155, 9)
    elif name == 'miller':
        d.transmit(h, p['miller_tx'], b'\x00\x55', pin=0, baud=1000000)
    elif name == 'xy':
        d.Controller(h, p, pin_clk=0, pins_data=(2, 3), bit_hz=1000000,
                     together=False).send(123, 456)
    elif name in ('tlc', 'dual'):
        d.Tlc5620(h, 0, p['tlc5620']).write(2, 90)
        if name == 'dual':
            from mimic.host import SMConfig
            import programs
            tx = programs.uart_tx
            h.load_program(tx, 1)
            cfg = SMConfig.for_program(tx).set_out_shift(True, False, 32)
            cfg.set_out_pins(4, 1).set_sideset_pins(4).set_clkdiv(10)
            h.sm_init(1, cfg)
            h.sm_set_pins(1, 16, 16)
            h.sm_set_pindirs(1, 16, 16)
            h.put(1, 0x55)
            h.set_enabled(2)
    else:
        raise ValueError(name)


def writes(name):
    sim = Sim()
    bus = sim.host.bus
    write = bus.write
    result = []

    def record(addr, value):
        # Preload short vectors while stopped so Pico latency cannot split them.
        result.append((addr, value & ~15 if addr == R.CTRL else value))
        write(addr, value)

    bus.write = record
    configure(name, sim.host)
    enabled = sim.host._enable
    result.append((R.CTRL, enabled | enabled << R.CTRL_CLKDIV_RESTART_LSB))
    return result


def generate(target):
    target.mkdir()
    for name in CASES:
        (target / (name + '.txt')).write_text(''.join(
            f'{a} {b}\n' for a, b in writes(name)))
