"""DMX512 transmitter: host driver for sw/examples/dmx_tx.pio."""
from .. import isa
from .. import regs as R
from ..host import SMConfig


class DmxTx:
    def __init__(self, host, sm, prog, pin, clk_hz=50e6):
        self.host, self.sm = host, sm
        self.frame, self.slot = prog.public["frame"], prog.public["slot"]
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_out_pins(pin, 1).set_sideset_pins(pin)
        c.set_out_shift(True, False, 32)
        c.set_fifo_join("tx")                 # eight slots of slack for a slow host
        c.set_host_width(8)                   # one byte on SPI per slot
        c.set_clkdiv(clk_hz / 1e6)            # one cycle per microsecond
        host.sm_init(sm, c, initial_pc=self.slot)
        host.sm_set_pins(sm, 1 << pin, 1 << pin)      # idle level before driving
        host.sm_set_pindirs(sm, 1 << pin, 1 << pin)
        host.set_enabled(1 << sm)

    def idle(self):
        """True when every slot handed over has left the pin."""
        return (self.host.tx_empty(self.sm)
                and self.host.bus.read(R.sm_reg(self.sm, R.SM_ADDR)) == self.slot)

    def send(self, slots, start_code=0, timeout=1_000_000):
        """Send one frame: break, mark, the start code and `slots` (up to 512
        bytes). Returns when the last byte is in the FIFO."""
        if len(slots) > 512:
            raise ValueError("a DMX512 frame has at most 512 slots")
        for _ in range(timeout):
            if self.idle():
                break
        else:
            raise TimeoutError("the previous frame did not finish")
        self.host.sm_exec(self.sm, isa.encode_jmp(isa.JMP_ALWAYS, self.frame))
        for byte in [start_code] + list(slots):
            self.host.put_blocking(self.sm, byte)
