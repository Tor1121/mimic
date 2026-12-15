"""IEEE 1149.1 serial target. TCK on pad 3, two-bit IR. The instruction
01 selects IDCODE, 10 a 32-bit user register, 00 and 11 one-bit BYPASS.
The target runs on machines 0..2 and uses the FIFO link from 1 to 2.
TMS and TDI should be stable through the high phase. Allow 24 chip clocks
per half period, including when using JtagMaster on machine 3.
"""
from .. import isa, regs as R
from ..host import SMConfig


class JtagTarget:
    def __init__(self, host, progs, tdi, tms, tdo, idcode, initial=0):
        if not 0 < idcode < 1 << 32 or not idcode & 1 or idcode & 0xFFE == 0xFE:
            raise ValueError("invalid IDCODE")
        if not 0 <= tdo < 8 or len({tdi, tms, tdo, 3}) != 4:
            raise ValueError("TDO needs its own bidirectional pad")
        host.set_enabled(7, False)
        host.bus.write(R.IRQ, 0xFF)
        host.sm_set_pindirs(1, 0, 1 << tdo)

        def load(sm, name):
            host.load_program(progs[name], sm)
            return SMConfig.for_program(progs[name])

        host.sm_init(0, load(0, "tap").set_jmp_pin(tms))
        route = load(1, "tap_route").set_in_pins(R.VPIN_IRQ_LSB).set_set_pins(tdo, 1)
        route.set_in_shift(False, True, 5).set_out_shift(True, False, 32)
        host.sm_init(1, route, initial_pc=progs["tap_route"].public["clock"])
        bank = load(2, "tap_registers").set_in_pins(tdi).set_out_pins(tdo, 1)
        bank.set_in_shift(True, False, 32).set_out_shift(True, False, 32)
        host.sm_init(2, bank)
        for dest, value in ((isa.MOVD_X, idcode), (isa.MOVD_Y, initial)):
            host.put(2, value)
            host.sm_exec(2, isa.encode_pull())
            host.sm_exec(2, isa.encode_mov(dest, 0, isa.SRC_OSR))
        host.sm_exec(2, isa.encode_out(isa.OUT_NULL, 32))
        host.sm_set_config(2, bank.set_out_shift(True, True, 32).set_tx_link())
        host.enable_in_sync(7)
