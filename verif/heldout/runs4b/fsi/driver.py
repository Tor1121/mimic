"""One write on an established FSI link. All host accesses use Mimic's driver."""
from pathlib import Path

from mimic import regs
from mimic.asm import assemble
from mimic.host import SMConfig

SOURCE = Path(__file__).with_name("fsi.pio").read_text()


def configure(host, programs):
    host.bus.write(regs.PAD_IN_INV, 1)
    host.bus.write(regs.PAD_OUT_INV, 1)
    host.crc_config(0, 4, 0x7)
    for sm, program in enumerate(programs):
        cfg = SMConfig.for_program(program)
        cfg.set_crc().set_set_pins(24, 2)
        cfg.set_out_pins(0, 1).set_in_pins(0)
        cfg.set_jmp_pin(24 if program.name == "listen" else 0)
        cfg.set_out_shift(False, False, 32).set_in_shift(False, False, 32)
        cfg.set_sideset_pins(1)
        host.load_program(program, sm)
        host.sm_init(sm, cfg)


def write_byte(host, slave, address, data, source=SOURCE):
    if not (0 <= slave < 4 and 0 <= address < 2**21 and 0 <= data < 256):
        raise ValueError("FSI write field outside wire width")
    programs = assemble(source)
    configure(host, [programs["request"], programs["response"]])
    host.sm_set_pins(0, 2, 3)
    host.sm_set_pindirs(0, 3, 3)
    # Left-align start, ID, ABS_AR, W=0, address and DS=0.
    host.put(0, 1 << 31 | slave << 29 | 4 << 26 | address << 4)
    host.put(0, data)
    host.enable_in_sync(3)


def acknowledged(host, slave):
    if not host.bus.read(regs.IRQ) & 2:
        raise TimeoutError("no complete reply")
    reply = host.get(1)
    return (reply >> 4) == (0x10 | slave << 2) and host.crc_value(4) == 0


def listen(host, slave, address):
    programs = assemble(SOURCE)
    configure(host, [programs["listen"], programs["acknowledge"]])
    host.put(0, 1 << 28 | slave << 26 | 4 << 23 | address << 1)
    host.put(1, 1 << 31 | slave << 29)
    host.enable_in_sync(3)
