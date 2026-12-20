"""A single SPI exchange using the existing queues and both shift registers."""
from pathlib import Path

from mimic import isa, regs
from mimic.asm import assemble
from mimic.host import SMConfig


def program():
    return assemble(Path(__file__).with_name("spi_burst.pio").read_text())["spi_burst"]


def configuration(prog, first, reply):
    cfg = SMConfig.for_program(prog)
    cfg.set_in_pins(first).set_jmp_pin(first + 2)
    cfg.set_out_pins(reply, 1).set_sideset_pins(reply)
    cfg.set_in_shift(False, False, 32).set_out_shift(False, True, 32)
    cfg.set_clkdiv_int_frac(1)
    cfg.set_watchdog(prog.public["check"], 4)
    return cfg


class Burst:
    """One shot. Keep select high and the clock low until arm() returns."""
    def __init__(self, host, sm=0, mosi=0, miso=3):
        if sm not in range(4) or mosi not in range(6) or miso not in range(8):
            raise ValueError("Use a machine from 0 to 3 and four bidirectional pads")
        if mosi <= miso <= mosi + 2:
            raise ValueError("Give the reply its own pin")
        self.sm, self.host, self.reply = sm, host, miso
        self.prog = program()
        self.cfg = configuration(self.prog, mosi, miso)
        self.pending = False

    def arm(self, response=b""):
        """Load up to 20 bytes before the transaction. Unused bytes go high."""
        raw = bytes(response)
        if len(raw) > 20:
            raise ValueError("At most 20 reply bytes")
        if self.pending:
            raise RuntimeError("Collect the previous result before arming")
        words = [int.from_bytes(raw.ljust(20, b'\xff')[k:k + 4], 'big') for k in range(0, 20, 4)]
        h, sm = self.host, self.sm
        h.load_program(self.prog, sm)
        h.sm_init(sm, self.cfg)
        h.sm_set_pindirs(sm, 0, 1 << self.reply)
        h.put(sm, words[0])
        h.sm_exec(sm, isa.encode_pull())
        h.bus.idle(2)
        for word in words[1:]:
            h.put(sm, word)
        h.set_enabled(1 << sm)
        self.pending = True

    def poll(self):
        """None while waiting, then (complete bytes, extra bit count, extra bits)."""
        if not self.pending:
            raise RuntimeError("Arm the target first")
        h, sm = self.host, self.sm

        def get(reg):
            return h.bus.read(regs.sm_reg(sm, reg))

        pc = get(regs.SM_ADDR)
        labels = self.prog.public
        if pc not in (labels["finished"], labels["overflow"]):
            return None
        h.bus.idle(1)
        h.set_enabled(1 << sm, False)
        self.pending = False
        if pc == labels["overflow"]:
            raise BufferError("The controller sent more than 160 bits")
        received = bytearray()
        while not h.rx_empty(sm):
            received += h.get(sm).to_bytes(4, 'big')
        count = get(regs.SM_DBG_STATE) & 63
        bits = get(regs.SM_DBG_ISR) & ((1 << count) - 1)
        size, tail = divmod(count, 8)
        received += (bits >> tail).to_bytes(size, 'big')
        return bytes(received), tail, bits & ((1 << tail) - 1)
