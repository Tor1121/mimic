# SPDX-License-Identifier: Apache-2.0
"""Load the programs and a position table independent of all live inputs."""
from functools import lru_cache
from pathlib import Path

from mimic.asm import assemble
from mimic.host import SMConfig
from mimic import regs as R

HERE = Path(__file__).resolve().parent
READY, STROBE, PULSE, CODED = 12, 4, 5, 6
HZ = 48_000_000
SLOT = 64


def term(value):
    """The table is a reflected byte remainder. The byte update shifts left."""
    for _ in range(8):
        value = (value >> 1) ^ (0x8408 if value & 1 else 0)
    return value


def advance(previous, value):
    return ((previous & 255) << 8) ^ term((previous >> 8) ^ value)


@lru_cache(maxsize=1)
def contribution():
    # For each possible position and nibble, finish this partial frame
    # with zeros. The high and low nibbles contribute additively over XOR.
    rows = []
    for after in range(32):
        for nibble in range(16):
            check = term(nibble << (4 if after % 2 else 0))
            for _ in range(after // 2):
                check = advance(check, 0)
            rows.append(check)
    return tuple(rows)


def install(host, *, change=False):
    text = (HERE/"send.pio").read_text()
    if change:
        # Replace the data intake, leaving the parallel check path alone.
        old = "in pins, 4\n    wait 0 gpio 4"
        assert text.count(old) == 1
        text = text.replace(old, old.replace("in pins","in y"))
    programs = assemble(text)
    host.store_write(0,contribution())
    host.crc_config(0,16,1)
    host.coder_config(nrzi=False,stuff=5,idle=1)
    for i,name in enumerate(("contribute","pack","pulse")):
        program = programs[name]
        host.load_program(program,i)
        c = SMConfig.for_program(program)
        if i == 0:
            c.set_set_pins(24,3).set_crc().set_in_pins(0)
            c.set_in_shift(False,False,32).set_out_shift(False,False,32)
        elif i == 1:
            c.set_set_pins(READY,1).set_in_pins(0).set_in_shift(False,True,32)
            c.set_jmp_pin(R.VPIN_CRC_BIT)
        else:
            c.set_clkdiv(32).set_tx_link().set_out_shift(False,True,32)
            c.set_sideset_pins(PULSE).set_out_pins(CODED,2).set_jmp_pin(CODED).set_coder()
        host.sm_init(i,c)
    outputs = 1 << PULSE | 3 << CODED
    host.sm_set_pins(2,(1 << PULSE) | (1 << CODED),outputs)
    host.sm_set_pindirs(2,outputs,outputs)
    host.look_up(0)
    host.enable_in_sync(0b111)
    return programs


def message(model, channels=(1024,)*8):
    if not 1 <= model <= 63 or len(channels) != 8 or not all(1 <= x <= 2046 for x in channels):
        raise ValueError("Expected a normal model and eight lower-bank channel values")
    field = sum(x << (12*i) for i,x in enumerate(channels))
    return bytes([model,0,0])+field.to_bytes(12,"little")+bytes(1)


def bench():
    """External nibble source plus ordinary pad readback on the driven pins."""
    from mimic.sim import Sim
    def pads():
        oe = chip.model.pads_oe
        return (chip.pads_in & ~oe) | (chip.model.pads_out & oe)
    chip = Sim(pads=pads)
    return chip


def feed(chip, body):
    """Transfer high nibble first. The strobe is low between nibbles."""
    if len(body)!=16 or not chip.out[-1] & (1 << READY):
        raise ValueError("Expected 16 bytes and READY")
    for value in body:
        for data in (value >> 4,value & 15):
            chip.pads_in = data
            chip.run(8)
            chip.pads_in = data | (1 << STROBE)
            chip.run(16)
            chip.pads_in = data
            chip.run(SLOT-24)
    chip.pads_in = 0
