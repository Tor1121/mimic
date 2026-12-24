# SPDX-License-Identifier: Apache-2.0
"""The upload is independent of both the training data and the query order."""
from pathlib import Path
from mimic import isa, regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

HERE = Path(__file__).resolve().parent
IMAGES = assemble((HERE / "sample.pio").read_text())
STAMP, TRIGGER, IDLE = 1<<6, 1<<7, 1<<8
VALID, READY, SAMPLE, BEAT = 1<<4, 1<<8, 1<<9, 1<<10


def install(h, divider=1, fair=True, workers=True, width=4):
    assert width in (4,5)
    recorder="record" if width==4 else "record_five"
    if fair:
        h.page_fair()
    h.store_page(0, IMAGES["select_trace"])
    h.store_page(16, IMAGES["worker"])
    for i,name in enumerate(["worker","worker","select_trace",recorder]):
        program=IMAGES[name]
        c=SMConfig.for_program(program)
        if i<3:
            c._field("extctrl",R.EXTCTRL_PAGES_LSB,1,1)
        if i<2:
            c.set_set_pins(27,5).set_out_pins(10,1)
        if i==2:
            c.set_clkdiv(divider).set_sideset_pins(27).set_in_pins(11)
            c.set_out_pins(8,1).set_set_pins(0,5)
        if i==3:
            c.set_in_pins(11).set_sideset_pins(9).set_in_shift(False, True, width)
        h.load_program(program,i)
        h.sm_init(i,c)
    h.sm_exec(2,isa.encode_set(isa.SET_PINDIRS,31))
    h.put(3,0xe01 if width==4 else 0x700)
    h.put(3,0xf000)
    h.stream_rx(3,32,480)
    h.enable_in_sync(15 if workers else 12)


def receive(h):
    h.bus.write(R.SYSCFG,1<<R.SYSCFG_HOSTNIB_W_LSB)
    prog=IMAGES["serial"]
    h.load_program(prog)
    for sm in range(4):
        c=SMConfig.for_program(prog).set_out_shift(True,False,32)
        c.set_host_width(8).set_out_pins(12+sm,1).set_set_pins(12+sm,1)
        h.sm_init(sm,c)
    h.enable_in_sync(15)
