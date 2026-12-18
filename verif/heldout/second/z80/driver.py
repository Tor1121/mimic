"""Non-blind second attempt. Extend the round-two bus with external /WAIT."""
from pathlib import Path

from mimic import regs as R
from mimic.asm import assemble
from verif.heldout.runs2.z80.driver import CPU, READS, SAMPLE, Z80Bus, programs

SOURCE = Path(__file__).with_name("wait.pio").read_text()
WAIT = 15  # ui_in[7] is independent of uo_out[7] (/WR).


class WaitBus(Z80Bus):
    def __init__(self, host, div=5, source=SOURCE):
        if div < 2:
            raise ValueError("allow at least two chip clocks per half T")
        progs = programs()
        progs.update(assemble(source))
        super().__init__(host, progs, div)
        # The bus is idle. Both the bus sequencer and sampler must see
        # the same synchronized request at the same falling edge.
        host.bus.write(R.PAD_IN_INV, 1 << WAIT)
        for sm in (CPU, SAMPLE):
            reg = R.sm_reg(sm, R.SM_EXECCTRL)
            host.bus.write(reg, host.bus.read(reg) | WAIT << R.EXECCTRL_JMP_PIN_LSB)
        reg = R.sm_reg(SAMPLE, R.SM_SHIFTCTRL)
        threshold = R.SHIFTCTRL_PUSH_THRESH_LSB
        host.bus.write(reg, (host.bus.read(reg) & ~(31 << threshold)) | 16 << threshold)

    def run(self, cycles, timeout=100_000):
        """Queue the round's bursts, selecting the byte at the end of each read."""
        got = []
        for k in range(0, len(cycles), self.group):
            group = cycles[k:k + self.group]
            words = [self.word(c) for c in group]
            for _ in range(timeout):
                if self.idle():
                    break
            else:
                raise TimeoutError("the bus never came to rest")
            self.host.set_enabled(1 << CPU, False)
            for word in words:
                self.host.put(CPU, word)
            self.host.set_enabled(1 << CPU, True)
            for kind, *_ in group:
                if kind in READS:
                    samples = self.host.get_blocking(SAMPLE, timeout)
                    got.append((samples >> 8 if kind == "fetch" else samples) & 255)
        return got
