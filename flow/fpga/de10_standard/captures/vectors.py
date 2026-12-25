"""Compile short held-out examples to SPI register writes on the PC."""
import importlib.util
import random
from pathlib import Path
from mimic import regs as R
from mimic.asm import assemble
from mimic.sim import Sim

ROOT = Path(__file__).resolve().parents[4] / 'verif/heldout'
HZ = 40_000_000

# name: source directory, observed bits, observation us, external wiring
# 256 = IEC jumpers, 257 = AM230x pair, 258 = observe pads 12..15
CASES = {
    'am230x': ('runs/am230x', 1, 6500, 257),
    'aud': ('runs/aud', 63, 24, 0),
    'em4100': ('runs/em4100', 1, 33300, 0),
    'nec': ('runs/ir_irmp', 1, 73000, 255),
    'tdm': ('runs/tdm_audio', 7, 60, 0),
    'pdi': ('runs2/avr_pdi', 3, 110, 255),
    'dcf77': ('runs2/dcf77', 1, 105000, 0),
    'flexray': ('runs2/flexray', 3, 110, 255),
    'sda2506': ('runs2/sda2506', 7, 600, 255),
    't55xx': ('runs2/t55xx', 3, 9000, 255),
    'caliper': ('runs3/caliper', 3, 2000, 0),
    'cec': ('runs3/cec', 1, 45000, 255),
    'cjtag': ('runs3/cjtag', 3, 100, 255),
    'dsi': ('runs3/dsi', 1, 27000, 0),
    'em4305': ('runs3/em4305', 1, 9500, 0),
    'rc6': ('runs3/ir_rc6', 3, 30000, 0),
    'sirc': ('runs3/ir_sirc', 3, 25000, 0),
    'microwire': ('runs3/microwire', 7, 60, 0),
    'miller': ('runs3/miller', 1, 60, 255),
    'morse': ('runs3/morse', 1, 500, 0),
    'pjdl': ('runs3/pjdl', 1, 1500, 0),
    'qi': ('runs3/qi', 1, 26000, 0),
    'rc': ('runs3/rc_encode', 1, 45000, 0),
    'vpw': ('runs3/sae_j1850_vpw', 1, 5000, 0),
    'sdq': ('runs3/sdq', 1, 1200, 255),
    'sle': ('runs3/sle44xx', 6, 900, 255),
    'step': ('runs3/stepper_motor', 31, 120, 0),
    'swim': ('runs3/swim', 1, 6500, 255),
    'tlc': ('runs3/tlc5620', 15, 25, 0),
    'pd': ('runs3/usb_power_delivery', 1, 700, 255),
    'epson': ('runs4/epson', 3, 60000, 258),
    'humax': ('runs4/humax_4phase', 3, 40000, 258),
    'xiaomi': ('runs4/xiaomi', 3, 30000, 258),
    'xmp': ('runs4/xmp', 3, 59000, 258),
    'iec': ('runs4b/iec', 7, 4700, 256),
    'pxx1': ('second4/pxx1', 1, 5000, 0),
    'scale': ('second/caliper', 3, 2000, 0),
    'sircs': ('runs/ir_irmp', 3, 24000, 255),
    'rc5': ('runs/ir_irmp', 1, 29000, 255),
    'speaker': ('runs/ir_irmp', 1, 23000, 255),
    'ir6': ('runs/ir_irmp', 1, 28000, 255),
    'biphase': ('runs/em4100', 1, 33300, 0),
    'psk': ('runs/em4100', 1, 8300, 0),
    'wide': ('runs/tdm_audio', 7, 60, 0),
    'fast': ('runs2/t55xx', 1, 9000, 255),
    'fsk': ('runs3/qi', 1, 32000, 0),
    'xy': ('runs/xy2-100', 15, 55, 0),
    'xy_pair': ('runs/xy2-100', 15, 55, 0),
    'mcs': ('runs/mcs48', 3, 25, 258),
    'z80': ('runs2/z80', 15, 25, 258),
    'maple': ('runs2/maple_bus', 3, 100, 255),
    'field': ('runs/em4100', 3, 33500, 0),
    'lpc': ('runs/lpc', 63, 90, 255),
    'fsi': ('runs4b/fsi', 3, 150, 255),
    'rffe': ('runs4b/mipi_rffe', 3, 60, 0),
    'digit': ('runs3/seven_segment', 255, 100, 0),
    'monitor': ('runs/aud', 63, 100, 255),
    'gpib': ('runs2/ieee488', 255, 1500, 255),
    'linkreset': ('runs3/swim', 1, 60, 255),
    'dual': ('runs3/tlc5620', 31, 200, 0),
}


def configure(name, h):
    folder = ROOT / CASES[name][0]
    spec = importlib.util.spec_from_file_location('driver', folder / 'driver.py')
    d = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(d)
    p = assemble(next(folder.glob('*.pio')).read_text())
    if name == 'am230x':
        d.Am230xSensor(h, 1, p['am230x_sensor'], 1, HZ).set_reading([55, 0, 23, 0])
        d.Am230xHost(h, 0, p['am230x_host'], 0, HZ).request()
    elif name == 'aud':
        d.AudTx(h, data=0, ck=4, audck_hz=1e6).branch(0x12345678)
    elif name == 'em4100':
        d.Em4100Tag(h, 0, p['em4100_tag'], 0, HZ).present(range(10))
    elif name in ('sircs', 'rc5', 'speaker', 'ir6'):
        if name == 'sircs':
            d.IrCarrier(h, 1, p['ir_carrier'], 1, 0, HZ)
        protocol = 'RC6' if name == 'ir6' else name.upper()
        d.IrTx(h, 0, p, 0, HZ).send(protocol, 1, 2)
    elif name in ('biphase', 'psk'):
        d.Em4100Tag(h, 0, p['em4100_' + name], 0, HZ,
                    biphase=name == 'biphase', psk=name == 'psk').present(range(10))
    elif name == 'wide':
        d.TdmTx(h, 0, 0, 1, 2, 16, 16, fsync_high=16, clkdiv=20).send_frame([123, 456])
    elif name == 'fast':
        d.T55xxReader(h, 0, p, 0, HZ, fast=True).read(2)
    elif name == 'fsk':
        d.Carrier(h, p['qi_fsk'], 0).respond('ACK')
    elif name == 'nec':
        d.IrTx(h, 0, p, 0, HZ).send('NEC', 1, 2)
    elif name == 'tdm':
        d.TdmTx(h, 0, 0, 1, 2, 16, 16, clkdiv=20).send_frame([123, 456])
    elif name == 'pdi':
        d.Pdi(h).send([d.sts(1, 42)])
    elif name == 'dcf77':
        d.Dcf77Tx(h, 0, p['dcf77'], 0, per_word=1)
        h.put(0, 1)
    elif name == 'flexray':
        d.FlexRayTx(h, 0, 0, bitrate=2500000).send([d.header(1, 0, 0)])
    elif name == 'sda2506':
        d.Controller(h).start_read(42)
    elif name == 't55xx':
        d.T55xxReader(h, 0, p, 0, HZ, carrier_sm=1, carrier_pin=1).read(2)
    elif name == 'caliper':
        d.Caliper(h, 0, p['caliper'], 0, 1, 123, 456)
    elif name == 'cec':
        d.Initiator(h, p, 0).start([0x4f])
    elif name == 'cjtag':
        d.Probe(h, p['cjtag'], divider=20)
    elif name == 'dsi':
        d.DsiTx(h, 0, p['dsi_tx'], 0).send(90)
    elif name == 'em4305':
        d.Reader(h, p['em4305_reader'], pin=0).send('read', 2)
    elif name == 'rc6':
        d.Rc6Tx(h, p, led=1).send(1, 2)
    elif name == 'sirc':
        d.SircTx(h, 0, p['ir_sirc_tx'], 0).send(12, 2, 1)
    elif name == 'microwire':
        d.Microwire(h, 0, p['microwire']).transfer(0x155, 9)
    elif name == 'miller':
        d.transmit(h, p['miller_tx'], b'\x00\x55', pin=0, baud=1000000)
    elif name == 'morse':
        d.MorseTx(h, p['morse_tx'], 0, divider=4).send('SOS')
    elif name == 'pjdl':
        d.send(h, p, 0, [90], rng=random.Random(1))
    elif name == 'qi':
        d.LoadModulator(h, p['qi_load'], 0).send(1, [42])
    elif name == 'rc':
        d.RcEncode(h, 0, p['rc_encode'], 0).send('01f0' * 3)
    elif name == 'vpw':
        d.Transmitter(h, p['vpw_tx'], pin=0).send([1], [42])
    elif name == 'sdq':
        d.Controller(h, p)
        h.put(0, (90 << 1) | 1)
    elif name == 'sle':
        reader = d.Reader(h, p)
        h.put(0, reader.entry['reset'])
    elif name == 'step':
        d.Stepper(h, 0, p['stepper_motor']).start([(4, 2, 40), (-3, 4, 40)])
    elif name == 'linkreset':
        d.Swim(h, p)._load('swim_reset')
    elif name == 'swim':
        d.Swim(h, p)._load('swim_entry')
    elif name in ('xy', 'xy_pair'):
        d.Controller(h, p, pin_clk=0, pins_data=(2, 3), bit_hz=1000000,
                     together=name == 'xy_pair').send(123, 456)
    elif name == 'mcs':
        d.Mcs48Cpu(h, 0, div=4).start(16, 3)
    elif name == 'z80':
        d.Z80Bus(h, div=20).run([('mem_wr', 5, 90), ('io_wr', 3, 85)])
    elif name == 'maple':
        d.MapleTx(h, p, phase_ns=400).send(1, 32, 0)
    elif name == 'field':
        d.Em4100Field(h, 1, p['em4100_field'], 1, HZ)
        d.Em4100FieldTag(h, 0, p['em4100_tag_field'], 0, 1).present(range(10))
    elif name == 'lpc':
        cpu = d.LpcHost(h, 0, p['lpc_host'])
        cpu.request([d.IO_WRITE] + cpu._addr(18, 4) + cpu._data(90))
        h.bus.write(R.sm_reg(0, R.SM_CLKDIV), 20 << 16)
    elif name == 'fsi':
        d.write_byte(h, 1, 16, 90)
        for sm in (0, 1):
            h.bus.write(R.sm_reg(sm, R.SM_CLKDIV), 10 << 16)
    elif name == 'rffe':
        d.start_master(h)
        d.write_register(h, 1, 2, 90)
        h.bus.write(R.sm_reg(0, R.SM_CLKDIV), 2 << 16)
    elif name == 'digit':
        d.start(h, 0, p['seven_segment'])
    elif name == 'monitor':
        d.AudMonitor(h, audck_hz=250000)
        # One 8-bit write, no RAM peer to supply the Ready flag.
        h.put(0, 11)
        h.put(0, ((12 | d.SIZE[8]) << 4) | (16 << 8))
        h.put(0, 90 << 8)
    elif name == 'gpib':
        source = d.Gpib(h, div=4000)
        source.set_lines(90)
        source.set_lines(0)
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
    elif name == 'pd':
        d.Port(h, p).send(b'\x01\x00')
    elif name == 'epson':
        d.start(h, p, 40, dict(D=1, S=2, OBC=3, T1=0, T2=1, F1=2, F2=3), False)
    elif name == 'humax':
        d.send(h, p, HZ, (1, 2, 3))
    elif name == 'xiaomi':
        d.setup_tx(h, p, HZ)
        h.put(0, d.press_word(1, 2))
        h.enable_in_sync(3)
    elif name == 'xmp':
        d.start(h, p['xmp_tx'], d.press_words(1, 2, 3), HZ)
    elif name == 'iec':
        d.start(h, HZ, 90)
    elif name == 'pxx1':
        # Known model 55 vector and CRC from test_pxx1.py, no external header.
        data = bytes([55, 0, 0]) + bytes.fromhex('000440') * 4 + bytes.fromhex('00bca9')
        bits = ''.join(f'{b:08b}' for b in data).replace('11111', '111110')
        stream = f'{len(bits)-1:08b}' + bits
        d.start(h, p, [int(stream[i:i+32].ljust(32, '0'), 2) for i in range(0, len(stream), 32)])
    elif name == 'scale':
        d.send(h, p['scale24'], (123, 456))
    else:
        raise ValueError(name)


def writes(name):
    sim = Sim()
    bus = sim.host.bus
    write = bus.write
    result = []

    def record(addr, value):
        # Preload short vectors while stopped so Pico latency cannot split them.
        result.append((addr, value & (~14 if name == 'pd' else ~15) if addr == R.CTRL else value))
        write(addr, value)

    bus.write = record
    configure(name, sim.host)
    enabled = sim.host._enable
    result.append((R.CTRL, enabled | enabled << R.CTRL_CLKDIV_RESTART_LSB))
    return result


if __name__ == '__main__':
    import sys
    target = Path(sys.argv[1])
    target.mkdir(exist_ok=True)
    for name in CASES:
        (target / (name + '.txt')).write_text(''.join(
            f'{a} {b}\n' for a, b in writes(name)))
